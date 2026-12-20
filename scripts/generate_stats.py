"""Обновляет assets/top-languages.svg и assets/commit-overview.svg по коммитам автора во всех его репозиториях.

Запускается GitHub Action'ом (см. .github/workflows/update-stats.yml). Нужен токен в переменной STATS_TOKEN
(PAT с правами repo и read:org: приватные репозитории и организация иначе не видны).
"""
import collections
import json
import math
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
COLORS = {"Python": "#3572A5", "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "CSS": "#a9a1e8", "Kotlin": "#A97BFF",
          "Shell": "#89e051", "HTML": "#e34c26", "Java": "#b07219", "Dart": "#00B4AB", "PHP": "#4F5D95",
          "Go": "#00ADD8", "Other": "#7a88a8"}
FONT = "Segoe UI, Ubuntu, Sans-Serif"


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
        subprocess.run(["git", "clone", "-q", "--bare", "--single-branch", url, dst], capture_output=True)
        if not os.path.isdir(dst):
            continue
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
    render_languages(langs)
    render_overview(years, used)
    print("commits", sum(years.values()), "repos", used)


def text(x, y, s, size, fill, weight="400", anchor="start"):
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}">{s}</text>')


def render_languages(langs):
    total = sum(langs.values())
    main_ = [(k, v) for k, v in langs.most_common() if v / total >= 0.01][:7]
    other = total - sum(v for _, v in main_)
    if other > 0:
        main_.append(("Other", other))
    W, H, cx, cy, R, r = 495, 215, 405, 118, 60, 36
    top = max(v for _, v in main_)
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Top languages by commit">',
         '<rect x="0.5" y="0.5" width="494" height="214" rx="4.5" fill="#1a1b27"/>',
         text(25, 35, "Top Languages by Commit", 18, "#70a5fd", "600")]
    angle = -math.pi / 2
    for name, v in main_:
        frac = v / total
        a2 = angle + 2 * math.pi * frac
        large = 1 if frac > 0.5 else 0
        pts = [(R, angle), (R, a2), (r, a2), (r, angle)]
        xy = [(cx + rr * math.cos(a), cy + rr * math.sin(a)) for rr, a in pts]
        d = (f"M{xy[0][0]:.2f},{xy[0][1]:.2f} A{R},{R} 0 {large} 1 {xy[1][0]:.2f},{xy[1][1]:.2f} "
             f"L{xy[2][0]:.2f},{xy[2][1]:.2f} A{r},{r} 0 {large} 0 {xy[3][0]:.2f},{xy[3][1]:.2f} Z")
        p.append(f'<path d="{d}" fill="{COLORS.get(name, "#7a88a8")}"/>')
        angle = a2
    y = 64
    for name, v in main_:
        color = COLORS.get(name, "#7a88a8")
        p.append(f'<rect x="25" y="{y - 10}" width="12" height="12" rx="2" fill="{color}"/>')
        p.append(text(45, y, name, 13, "#38bdae"))
        p.append(f'<rect x="130" y="{y - 9}" width="150" height="9" rx="4.5" fill="#2a2c3d"/>')
        p.append(f'<rect x="130" y="{y - 9}" width="{max(4, 150 * v / top):.1f}" height="9" rx="4.5" fill="{color}"/>')
        p.append(text(335, y, f"{100 * v / total:.1f}%", 13, "#38bdae", anchor="end"))
        y += 18
    p.append(text(25, 207, "share of lines changed in my commits, all repos (incl. private)", 9, "#7a88a8"))
    p.append("</svg>")
    open("assets/top-languages.svg", "w", encoding="utf-8").write("\n".join(p))


CHART_YEARS = 7  # на графике последние N лет; цифры сверху считаются за все годы


def render_overview(years, used):
    total = sum(years.values())
    first, last = int(min(years)), int(max(years))
    window = list(range(max(first, last - CHART_YEARS + 1), last + 1))
    counts = [years.get(str(y), 0) for y in window]
    mx = max(counts)
    W, H = 495, 240
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Commit overview">',
         '<rect x="0.5" y="0.5" width="494" height="239" rx="4.5" fill="#1a1b27"/>',
         text(25, 35, "Commit Overview", 18, "#70a5fd", "600")]
    stats = [(f"{total:,}".replace(",", " "), "commits"), (str(used), "repositories"),
             (str(last - first + 1), "years active"), (f"{first}", "active since")]
    col = (W - 50) / len(stats)
    for i, (num, label) in enumerate(stats):
        p.append(text(f"{25 + i * col:.1f}", 72, num, 22, "#bf91f3", "700"))
        p.append(text(f"{25 + i * col:.1f}", 90, label, 11, "#38bdae"))
    n = len(window)
    gap = 14
    bw = (W - 50 - gap * (n - 1)) / n
    base, top = 190, 112
    for i, (yr, c) in enumerate(zip(window, counts)):
        h = max(2, (base - top - 14) * c / mx)
        bx = 25 + i * (bw + gap)
        p.append(f'<rect x="{bx:.1f}" y="{base - h:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="3" fill="#bf91f3"/>')
        p.append(text(f"{bx + bw / 2:.1f}", f"{base - h - 4:.1f}", c, 10, "#38bdae", anchor="middle"))
        p.append(text(f"{bx + bw / 2:.1f}", base + 14, yr, 11, "#7a88a8", anchor="middle"))
    p.append(text(25, 230, f"commits per year (last {CHART_YEARS} years) in the main branch of my repositories; totals above are for all years", 9, "#7a88a8"))
    p.append("</svg>")
    open("assets/commit-overview.svg", "w", encoding="utf-8").write("\n".join(p))


if __name__ == "__main__":
    main()
