"""Собирает data/stats.json: коммиты и языки автора по всем его репозиториям, календарь вкладов и стрик.

Картинки по этим данным рисует scripts/render.py.

Запускается GitHub Action'ом (см. .github/workflows/update-stats.yml). Нужен токен в переменной STATS_TOKEN
(PAT с правами repo и read:org: приватные репозитории и организация иначе не видны).
"""
import collections
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile

TOKEN = os.environ["STATS_TOKEN"]
USER = os.environ.get("STATS_USER", "ElmarNazarov")
ORGS = [o for o in os.environ.get("STATS_ORGS", "RMG-DEVELOP").split(",") if o]
EMAILS = [e for e in os.environ.get(
    "STATS_EMAILS",
    "elmar.nazarov.a@gmail.com,250116174+ElmarNazarov@users.noreply.github.com,"
    "103438030+ElmarNazarov@users.noreply.github.com,elmar@rmgroup.website",
).split(",") if e]
# репозитории, где у автора нет своей работы (форки чужих проектов не считаем)
SKIP_FORKS = True

LANG = {
    ".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript",
    ".mjs": "JavaScript", ".cjs": "JavaScript", ".css": "CSS", ".scss": "CSS", ".html": "HTML",
    ".kt": "Kotlin", ".java": "Java", ".dart": "Dart", ".sh": "Shell", ".sql": "SQL", ".go": "Go",
    ".rs": "Rust", ".c": "C", ".cpp": "C++", ".h": "C", ".swift": "Swift", ".php": "PHP", ".vue": "Vue", ".cs": "C#",
}
SKIP = ("node_modules/", "package-lock.json", ".min.", "versions/", ".contentlayer/", "venv/", "site-packages/",
        "/vendor/", "dist/", "build/", "generated/", "static/admin/", "/pods/", "bootstrap", "jquery", ".bundle.")
OUT = "data/stats.json"


def api(path):
    r = subprocess.run(["gh", "api", "--paginate", path, "-q", ".[] | [.full_name, .fork] | @tsv"],
                       capture_output=True, text=True, env={**os.environ, "GH_TOKEN": TOKEN})
    if r.returncode != 0:
        # любая ошибка доступа = неполные данные: лучше упасть, чем перезаписать картинки неверными цифрами
        sys.exit(f"ERROR: {path}: {(r.stderr or r.stdout).strip()[:300]}")
    return [l.split("	") for l in r.stdout.splitlines() if "	" in l]


def repos():
    found = {}
    for full, fork in api("user/repos?affiliation=owner&per_page=100"):
        if full.split("/")[0] == USER:
            found[full] = fork == "true"
    for org in ORGS:
        for full, fork in api(f"orgs/{org}/repos?per_page=100"):
            found[full] = fork == "true"
    return found


def main():
    years, langs, used = collections.Counter(), collections.Counter(), 0
    tmp = tempfile.mkdtemp()
    for full, fork in sorted(repos().items()):
        dst = os.path.join(tmp, full.replace("/", "__"))
        url = f"https://x-access-token:{TOKEN}@github.com/{full}.git"
        for _ in range(2):
            ok = subprocess.run(["git", "clone", "-q", "--bare", "--single-branch", url, dst], capture_output=True).returncode == 0
            if ok:
                break
            shutil.rmtree(dst, ignore_errors=True)
        if not ok:
            # молча пропущенный репозиторий = заниженные цифры
            sys.exit(f"ERROR: cannot clone {full}")
        cmd = ["git", "-C", dst, "log", "--no-merges", "--numstat", "--format=@@%ad", "--date=format:%Y"]
        cmd += ["--author=" + e for e in EMAILS]
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        local_years, local_langs = collections.Counter(), collections.Counter()
        for line in out.splitlines():
            if line.startswith("@@"):
                local_years[line[2:]] += 1
                continue
            parts = line.split("\t")
            if len(parts) != 3 or parts[0] == "-":
                continue
            p = parts[2].replace("\\", "/").lower()
            if any(s in p for s in SKIP):
                continue
            lang = LANG.get(os.path.splitext(p)[1])
            if lang:
                local_langs[lang] += int(parts[0]) + int(parts[1])
        if local_years:
            used += 1
        years.update(local_years)
        langs.update(local_langs)
        shutil.rmtree(dst, ignore_errors=True)
    shutil.rmtree(tmp, ignore_errors=True)
    if not years:
        sys.exit("no commits found: check STATS_TOKEN scopes and STATS_EMAILS")
    days = calendar(int(min(years)))
    stats = {"commits": sum(years.values()), "repos": used, "years": dict(sorted(years.items())),
             "languages": shares(langs), **streaks(days)}
    try:
        before = json.load(open(OUT, encoding="utf-8"))["commits"]
    except FileNotFoundError:
        before = 0
    if stats["commits"] < before * 0.9 and not os.environ.get("ALLOW_DROP"):
        sys.exit(f"ERROR: commits fell from {before} to {stats['commits']}, the data looks incomplete")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)
    print("commits", stats["commits"], "repos", used, "streak", stats["streak"]["days"])


def shares(langs):
    total = sum(langs.values())
    top = [(k, v) for k, v in langs.most_common() if v / total >= 0.01][:7]
    return [[k, round(100 * v / total, 1)] for k, v in top]


def calendar(first_year):
    """{дата: вклады} из календаря GitHub, от первого года до сегодня."""
    query = """query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){contributionsCollection(from:$f,to:$t){
      contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    now, days = datetime.datetime.now(datetime.timezone.utc), {}
    for year in range(first_year, now.year + 1):
        end = min(now, datetime.datetime(year, 12, 31, 23, 59, 59, tzinfo=datetime.timezone.utc))
        r = subprocess.run(["gh", "api", "graphql", "-f", "query=" + query, "-f", "u=" + USER, "-f", f"f={year}-01-01T00:00:00Z",
                            "-f", "t=" + end.strftime("%Y-%m-%dT%H:%M:%SZ")],
                           capture_output=True, text=True, encoding="utf-8", env={**os.environ, "GH_TOKEN": TOKEN})
        if r.returncode != 0:
            sys.exit(f"ERROR: calendar {year}: {(r.stderr or r.stdout).strip()[:300]}")
        for week in json.loads(r.stdout)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
    return days


def streaks(days):
    dates = sorted(days)
    runs, run = [], []
    for d in dates:
        if days[d]:
            run.append(d)
        elif d != dates[-1]:  # сегодня ещё не кончилось: пустой сегодняшний день стрик не прерывает
            if run:
                runs.append(run)
            run = []
    longest = max([len(r) for r in runs + [run]])
    year = dates[-365:]
    return {"updated": dates[-1], "year": [[d, days[d]] for d in year], "year_total": sum(days[d] for d in year),
            "streak": {"days": len(run), "since": run[0] if run else None, "longest": longest,
                       "counts": [days[d] for d in run]}}


if __name__ == "__main__":
    main()
