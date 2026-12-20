"""Гости на трассе профиля. Гость открывает issue с заголовком «ride: racer», экшн ставит его машину на картинку.

    python scripts/riders.py collect   собрать data/riders.json по всем таким issue
    python scripts/riders.py reply     ответить в открытых issue и закрыть их

Список каждый раз строится заново по issue, поэтому пропущенный запуск ничего не теряет, а чтобы убрать машину,
достаточно удалить issue. Из issue берутся только ник и вид машины из списка, текст гостя на картинку не попадает.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

KINDS = {"racer": "racer", "truck": "truck", "hover": "hovercar", "cub": "lion cub"}
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "riders.json")


def parse(title):
    """Вид машины из заголовка; None: это не заявка; "" : заявка с неизвестной машиной."""
    m = re.match(r"\s*ride:\s*(.*)$", title or "", re.I)
    if not m:
        return None
    kind = m.group(1).strip().lower()
    return kind if kind in KINDS else ""


def collect(issues, owner):
    """Одна машина на человека, действует последняя заявка. Хозяин профиля на трассе всегда."""
    people = {owner.lower(): {"user": owner, "kind": "cub", "issue": 0}}
    for i in sorted(issues, key=lambda i: i["number"]):
        user = (i.get("user") or {}).get("login", "")
        kind = parse(i["title"])
        if "pull_request" in i or not kind or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", user):
            continue
        people[user.lower()] = {"user": user, "kind": kind, "issue": i["number"]}
    return sorted(people.values(), key=lambda p: p["issue"])


def call(method, path, body=None):
    req = urllib.request.Request("https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"] + path, method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch(state):
    found, page = [], 1
    while True:
        part = call("GET", f"/issues?state={state}&per_page=100&page={page}&sort=created&direction=asc")
        found += part
        if len(part) < 100:
            return found
        page += 1


def answer(kind, owner):
    if kind:
        return (f"You're on the road! Your {KINDS[kind]} is now on https://github.com/{owner} (the picture can take a few minutes to refresh). "
                "Open another one any time to switch your ride.")
    return "I don't have that ride yet. Please open a new issue with one of these titles: " + ", ".join(f"`ride: {k}`" for k in KINDS) + "."


def main():
    owner = os.environ["GITHUB_REPOSITORY"].split("/")[0]
    if sys.argv[1:] == ["collect"]:
        people = collect(fetch("all"), owner)
        with open(OUT, "w", encoding="utf-8", newline="\n") as f:
            json.dump(people, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print("riders", len(people))
    elif sys.argv[1:] == ["reply"]:
        for i in fetch("open"):
            kind = parse(i["title"])
            if kind is None or "pull_request" in i:
                continue
            try:
                call("POST", f"/issues/{i['number']}/comments", {"body": answer(kind, owner)})
                call("PATCH", f"/issues/{i['number']}", {"state": "closed", "state_reason": "completed" if kind else "not_planned"})
                print("answered", i["number"])
            except urllib.error.HTTPError as e:
                print(f"issue {i['number']}: {e}", file=sys.stderr)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
