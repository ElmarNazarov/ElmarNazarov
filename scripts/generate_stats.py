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
    days, year_total, year = calendar(int(min(years)))
    contributions = collections.Counter()
    for d, n in days.items():
        contributions[d[:4]] += n
    stats = {"commits": sum(years.values()), "repos": used, "years": dict(sorted(years.items())),
             "contributions": dict(sorted(contributions.items())),
             "languages": shares(langs), **streaks(days, year), "year_total": year_total}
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
    """({дата: вклады} от первого года до сегодня, вклады за последний год): те же числа, что на странице профиля.

    Сутки считаем по моему часовому поясу: без заголовка Time-Zone сервер Actions получил бы календарь по UTC,
    и ночные коммиты попали бы во вчерашний день. Третьим отдаём последний год целыми неделями, с воскресенья.
    """
    def ask(args=""):
        query = "query($u:String!){user(login:$u){contributionsCollection%s{contributionCalendar{" \
                "totalContributions weeks{contributionDays{date contributionCount}}}}}}" % args
        r = subprocess.run(["gh", "api", "graphql", "-H", "Time-Zone: Asia/Baku", "-f", "query=" + query, "-f", "u=" + USER],
                           capture_output=True, text=True, encoding="utf-8", env={**os.environ, "GH_TOKEN": TOKEN})
        if r.returncode != 0:
            sys.exit(f"ERROR: calendar {args}: {(r.stderr or r.stdout).strip()[:300]}")
        c = json.loads(r.stdout)["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        return {d["date"]: d["contributionCount"] for w in c["weeks"] for d in w["contributionDays"]}, c["totalContributions"]

    recent, total = ask()
    today, days = max(recent), {}
    for year in range(first_year, int(today[:4]) + 1):
        got, _ = ask(f'(from:"{year}-01-01T00:00:00+04:00",to:"{year}-12-31T23:59:59+04:00")')
        days.update((d, n) for d, n in got.items() if d <= today)
    year = sorted(d for d in recent if d <= today)
    while datetime.date.fromisoformat(year[0]).weekday() != 6:  # 6 = воскресенье, как в графике GitHub
        year.pop(0)
    return days, total, year


def streaks(days, year):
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
    return {"updated": dates[-1], "year": [[d, days[d]] for d in year],
            "streak": {"days": len(run), "since": run[0] if run else None, "longest": longest,
                       "counts": [days[d] for d in run]}}


if __name__ == "__main__":
    main()
