"""Рисует картинки профиля (дневные и ночные) по data/stats.json и data/riders.json. Только стандартная библиотека.

    python scripts/render.py          все картинки
    python scripts/render.py stats    всё, кроме трассы гостей
    python scripts/render.py riders   только трасса гостей

Буквы вставлены контурами из scripts/fonts/glyphs.json: GitHub не даёт картинкам загружать шрифты.
"""
import datetime
import json
import math
import os
import random
import sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KINDS = {"racer": "Racer", "truck": "Truck", "hover": "Hovercar", "cub": "Lion cub"}
MAX_RIDERS, PER_LANE = 40, 5

THEMES = {
    "night": dict(sky=("#03201b", "#0f5a48"), orb="#c8f7dc", far="#0e4e40", towers=("#135746", "#196a55"), lit="#8dffcb", unlit="#0d4236",
                  road="#061a16", rail="#35e09a", dash="#7fbfa6", neon="#4dffb0", amber="#ffb547", ink="#eafff4", soft="#9ad0ba",
                  on_road="#c9f2df", glass="#06231d", tyre="#020b09", off="#17463a", panel="#0b2f27",
                  paint=("#2fe39a", "#b6f24a", "#18b8a0", "#f4fff9", "#ffb547", "#6fd0ff"),
                  cargo=("#2fe39a", "#128a6b", "#b6f24a", "#ffb547", "#6fd0ff", "#e6fff3", "#ff8d6b")),
    "day": dict(sky=("#bfe9d6", "#f3fbef"), orb="#ffd061", far="#a5dcc2", towers=("#2f8f70", "#3fa683"), lit="#f3ffd9", unlit="#23745b",
                road="#12382f", rail="#14a873", dash="#8fc9b3", neon="#12b87c", amber="#f08a24", ink="#07352a", soft="#3a6b5a",
                on_road="#dcf7ea", glass="#0d3a30", tyre="#071f1a", off="#cfe5da", panel="#e3f4ea",
                paint=("#12b87c", "#8ac926", "#0f8f86", "#ffffff", "#f59a2f", "#3fa9e0"),
                cargo=("#12b87c", "#0b6b52", "#9ad12f", "#f59a2f", "#3fa9e0", "#6b8f83", "#ea6a47")),
}
with open(os.path.join(ROOT, "scripts", "fonts", "glyphs.json"), encoding="utf-8") as f:
    FONTS = json.load(f)


def n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def width(s, size, font="sans"):
    f = FONTS[font]
    return sum(f["glyphs"].get(c, f["glyphs"]["-"])[0] for c in s) * size / f["upm"]


class Svg:
    def __init__(self, w, h, title, css=""):
        self.w, self.h, self.title, self.css, self.body, self.defs, self.used = w, h, title, css, [], [], {}

    def add(self, *parts):
        self.body.extend(parts)

    def text(self, x, y, s, size, fill, font="sans", anchor="start"):
        f, pen, out = FONTS[font], 0, []
        x -= {"start": 0, "middle": 0.5, "end": 1}[anchor] * width(s, size, font)
        for c in s:
            c = c if c in f["glyphs"] else "-"
            adv, d = f["glyphs"][c]
            if d:
                key = f"{font[0]}{ord(c)}"
                self.used[key] = d
                out.append(f'<use href="#{key}" x="{pen}"/>')
            pen += adv
        k = size / f["upm"]
        self.add(f'<g transform="translate({n(x)} {n(y)}) scale({k:.5f} {-k:.5f})" fill="{fill}">{"".join(out)}</g>')

    def gradient(self, key, a, b, oa=1, ob=1, down=True):
        self.defs.append(f'<linearGradient id="{key}" x1="0" y1="0" x2="{0 if down else 1}" y2="{1 if down else 0}">'
                         f'<stop offset="0" stop-color="{a}" stop-opacity="{oa}"/><stop offset="1" stop-color="{b}" stop-opacity="{ob}"/></linearGradient>')

    def save(self, theme, name):
        glyphs = "".join(f'<path id="{k}" d="{d}"/>' for k, d in sorted(self.used.items()))
        css = self.css + "@media (prefers-reduced-motion:reduce){*{animation:none!important}}" if self.css else ""
        out = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img">'
               f'<title>{escape(self.title)}</title>' + (f"<style>{css}</style>" if css else "")
               + f'<defs>{glyphs}{"".join(self.defs)}</defs>{"".join(self.body)}</svg>\n')
        path = os.path.join(ROOT, "assets", theme, name + ".svg")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(out)


# ----- машины и львёнок: рисунок смотрит вправо, (0, 0) = точка на дороге под серединой, длина около 124

SPIN = "@keyframes spin{to{transform:rotate(360deg)}}.w{animation:spin .7s linear infinite;transform-box:fill-box;transform-origin:center}"
BOB = "@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-2.5px)}}.b{animation:bob 1.1s ease-in-out infinite}"
HOVER = "@keyframes hov{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}.h{animation:hov 2.6s ease-in-out infinite}"


def wheel(x, c, r=12):
    return (f'<circle cx="{x}" cy="{-r}" r="{r}" fill="{c["tyre"]}"/><g class="w"><circle cx="{x}" cy="{-r}" r="{r - 4}" fill="none" '
            f'stroke="{c["neon"]}" stroke-width="2"/><path d="M{x - r + 4},{-r}h{2 * r - 8}M{x},{-2 * r + 4}v{2 * r - 8}" stroke="{c["neon"]}" stroke-width="1.6"/></g>')


def cub(x, y, r, c, visor=True):
    """Голова львёнка: центр (x, y), r = радиус мордочки."""
    mane = "".join(f'<circle cx="{n(x + r * 1.02 * math.cos(a))}" cy="{n(y + r * 1.02 * math.sin(a))}" r="{n(r * .42)}"/>'
                   for a in (i * math.pi / 6 for i in range(12)))
    ear = "".join(f'<circle cx="{n(x + k * r * .78)}" cy="{n(y - r * .86)}" r="{n(r * .34)}" fill="#f2b45a"/>'
                  f'<circle cx="{n(x + k * r * .78)}" cy="{n(y - r * .86)}" r="{n(r * .17)}" fill="#8a4a1e"/>' for k in (-1, 1))
    out = f'<g fill="#c96f22">{mane}</g>{ear}<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="#f7c873"/>'
    out += (f'<ellipse cx="{n(x + r * .12)}" cy="{n(y + r * .46)}" rx="{n(r * .46)}" ry="{n(r * .34)}" fill="#fff1d2"/>'
            f'<path d="M{n(x - r * .05)},{n(y + r * .22)}h{n(r * .34)}l{n(-r * .17)},{n(r * .2)}z" fill="#5a2c12"/>'
            f'<path d="M{n(x + r * .12)},{n(y + r * .4)}q{n(-r * .06)},{n(r * .26)} {n(-r * .28)},{n(r * .2)}'
            f'M{n(x + r * .12)},{n(y + r * .4)}q{n(r * .06)},{n(r * .26)} {n(r * .28)},{n(r * .2)}" fill="none" stroke="#5a2c12" '
            f'stroke-width="{n(r * .08)}" stroke-linecap="round"/>')
    if visor:
        return out + (f'<rect x="{n(x - r * .8)}" y="{n(y - r * .44)}" width="{n(r * 1.72)}" height="{n(r * .54)}" rx="{n(r * .25)}" fill="{c["glass"]}" '
                      f'stroke="{c["neon"]}" stroke-width="{n(r * .09)}"/><path d="M{n(x - r * .5)},{n(y - r * .27)}h{n(r * .62)}" stroke="{c["neon"]}" '
                      f'stroke-width="{n(r * .1)}" stroke-linecap="round"/>')
    return out + "".join(f'<circle cx="{n(x + k * r)}" cy="{n(y - r * .1)}" r="{n(r * .12)}" fill="#3a1c0c"/>' for k in (-.28, .48))


def ride(kind, paint, c, beam=True):
    light = (f'<path d="M62,-19L150,-34V2L62,-13Z" fill="url(#beam)"/>' if beam else "") + f'<rect x="55" y="-22" width="8" height="6" rx="2" fill="{c["amber"]}"/>'
    tail = f'<rect x="-63" y="-24" width="6" height="7" rx="2" fill="#ff5a4d"/>'
    shadow = f'<ellipse cx="0" cy="0" rx="62" ry="4" fill="#000" opacity=".35"/>'
    if kind == "truck":
        body = (f'<path d="M-62,-11L-60,-34L-8,-56L44,-33L64,-27L65,-11Z" fill="{paint}"/><path d="M-20,-46L-8,-51L34,-33L-30,-33Z" fill="{c["glass"]}"/>'
                f'<path d="M-60,-30L62,-25" stroke="{c["neon"]}" stroke-width="2"/>')
        return shadow + f'<g class="b">{light}{body}{tail}</g>' + wheel(-38, c, 13) + wheel(40, c, 13)
    if kind == "hover":
        body = (f'<path d="M-64,-26L-52,-34Q-22,-38 -14,-42Q4,-58 28,-48Q42,-40 64,-28Q50,-18 18,-17H-42Q-58,-18 -64,-26Z" fill="{paint}"/>'
                f'<path d="M-10,-41Q6,-53 25,-45Q34,-40 40,-35H-14Z" fill="{c["glass"]}"/><path d="M-60,-30L-66,-52L-40,-35Z" fill="{paint}"/>'
                f'<path d="M-48,-25H52" stroke="{c["neon"]}" stroke-width="2"/>')
        glow = "".join(f'<ellipse cx="{x}" cy="-13" rx="15" ry="4" fill="{c["neon"]}"/><path d="M{x - 13},-12L{x - 20},3H{x + 20}L{x + 13},-12Z" fill="{c["neon"]}" opacity=".28"/>'
                       for x in (-32, 32))
        return shadow + f'<g class="h">{light}{glow}{body}</g>'
    if kind == "cub":
        body = (f'<path d="M-62,-12L-60,-30Q-40,-38 -26,-34L-18,-24H16L24,-33Q50,-30 64,-18L65,-11Z" fill="{paint}"/>'
                f'<path d="M20,-33L32,-50L36,-49L31,-32Z" fill="{c["neon"]}" opacity=".6"/><path d="M-62,-30L-70,-46H-48L-46,-36Z" fill="{paint}"/>'
                f'<path d="M-56,-19H58" stroke="{c["neon"]}" stroke-width="2"/>')
        return shadow + f'<g class="b">{light}{cub(-1, -48, 19, c)}{body}{tail}</g>' + wheel(-38, c) + wheel(40, c)
    body = (f'<path d="M-62,-11L-61,-28Q-34,-30 -22,-33Q-4,-50 18,-45Q30,-41 40,-30Q60,-27 65,-15L64,-11Z" fill="{paint}"/>'
            f'<path d="M-14,-33Q0,-45 16,-41Q25,-37 31,-30Z" fill="{c["glass"]}"/><path d="M-60,-28L-66,-42H-46L-44,-31Z" fill="{paint}"/>'
            f'<path d="M-58,-20H58" stroke="{c["neon"]}" stroke-width="2"/>')
    return shadow + f'<g class="b">{light}{body}{tail}</g>' + wheel(-38, c) + wheel(40, c)


def place(drawing, x, y, s):
    return f'<g transform="translate({n(x)} {n(y)}) scale({n(s) if s >= 1 else f"{s:.2f}"})">{drawing}</g>'


DASH = "@keyframes road{to{stroke-dashoffset:-84}}.d{animation:road .9s linear infinite reverse}"


def dashes(x1, x2, y, c, w=4):
    return f'<path class="d" d="M{x1},{y}H{x2}" stroke="{c["dash"]}" stroke-width="{w}" stroke-dasharray="48 36"/>'


def sky(svg, c, night, rnd, horizon, orb, r):
    svg.gradient("sky", *c["sky"])
    svg.defs.append(f'<clipPath id="frame"><rect width="{svg.w}" height="{svg.h}" rx="18"/></clipPath>')
    svg.add('<g clip-path="url(#frame)">', f'<rect width="{svg.w}" height="{svg.h}" fill="url(#sky)"/>')
    if night:
        svg.add("".join(f'<circle cx="{n(rnd.uniform(0, svg.w))}" cy="{n(rnd.uniform(0, horizon))}" r="{n(rnd.uniform(.7, 1.8))}" fill="{c["orb"]}" '
                        f'opacity="{n(rnd.uniform(.3, .9))}"/>' for _ in range(60)))
    x, y = orb  # планета с кольцом: задняя половина кольца уходит за диск
    ring = lambda sweep: f'<path d="M{n(x - r * 1.75)},{n(y + r * .5)}A{n(r * 1.85)},{n(r * .42)} -16 0 {sweep} {n(x + r * 1.75)},{n(y - r * .5)}" fill="none" stroke="{c["neon"]}" stroke-width="{n(r * .09)}"/>'
    svg.add(ring(1), f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c["orb"]}"/>', ring(0))


def skyline(rnd, w, base, lo, hi, fill):
    d, x = "", -10
    while x < w:
        bw, bh = rnd.uniform(26, 64), rnd.uniform(lo, hi)
        d += f"M{n(x)},{base}V{n(base - bh)}" + (f"L{n(x + bw)},{n(base - bh - 20)}" if rnd.random() < .4 else f"H{n(x + bw)}") + f"V{base}Z"
        x += bw + rnd.uniform(0, 10)
    return f'<path d="{d}" fill="{fill}"/>'


def hero(stats, theme, c):
    w, h, base, night, rnd = 1000, 520, 388, theme == "night", random.Random(5)
    svg = Svg(w, h, "Elmar Nazarov, lead full-stack engineer. A lion cub drives through a city where every tower is a week of the past year.",
              DASH + SPIN + BOB + HOVER + "@keyframes pass{from{transform:translateX(-260px)}to{transform:translateX(1300px)}}.p{animation:pass 9s linear infinite}"
              "@keyframes blink{50%{opacity:.15}}.k{animation:blink 1.8s ease-in-out infinite}"
              "@keyframes wind{from{transform:translateX(60px);opacity:0}30%{opacity:.9}to{transform:translateX(-150px);opacity:0}}.s{animation:wind 1.1s linear infinite}")
    svg.gradient("beam", c["amber"], c["amber"], .55, 0, down=False)
    sky(svg, c, night, rnd, 220, (878, 92), 40)
    svg.add(skyline(rnd, w, base, 40, 105, c["far"]))
    svg.text(44, 112, "Elmar Nazarov", 60, c["ink"], "display")
    svg.text(47, 160, "Lead full-stack engineer, applied AI and ML", 31, c["ink"], "sans")

    days = stats["year"]
    weeks = [days[i:i + 7] for i in range(0, len(days), 7)]
    totals = [sum(v for _, v in wk) for wk in weeks]
    best, slot = max(totals) or 1, w / len(weeks)
    walls, lit, unlit = ["", ""], "", ""
    for i, (wk, t) in enumerate(zip(weeks, totals)):
        x, bw = i * slot + 1, slot - 2
        bh = 64 + 134 * t / best  # основание одинаковое, чтобы поместились семь окон
        walls[i % 2] += f"M{n(x)},{base}V{n(base - bh)}H{n(x + bw)}V{base}Z"
        for k in range(7):  # у текущей недели впереди пустые дни: окна есть, но не горят
            v = wk[k][1] if k < len(wk) else 0
            cell = f"M{n(x + 4)},{n(base - 12 - k * 8)}h{n(bw - 8)}v4h{n(8 - bw)}z"
            if v:
                lit += cell
            else:
                unlit += cell
    svg.add(*(f'<path d="{d}" fill="{f}"/>' for d, f in zip(walls, c["towers"])), f'<path d="{unlit}" fill="{c["unlit"]}"/>', f'<path d="{lit}" fill="{c["lit"]}"/>')
    i = totals.index(best)
    bx, by = i * slot + slot / 2, base - 198
    svg.add(f'<path d="M{n(bx)},{by}v-20" stroke="{c["neon"]}" stroke-width="2.5"/><circle class="k" cx="{n(bx)}" cy="{by - 22}" r="4.5" fill="{c["amber"]}"/>')

    svg.add(f'<rect y="{base}" width="{w}" height="{h - base}" fill="{c["road"]}"/><rect y="{base}" width="{w}" height="4" fill="{c["rail"]}"/>', dashes(0, w, 432, c))
    for kind, paint, delay, dur in (("hover", c["paint"][5], 1, 7), ("truck", c["paint"][2], 5, 13)):
        svg.add(f'<g class="p" style="animation-duration:{dur}s;animation-delay:-{delay}s">{place(ride(kind, paint, c), 0, 422, .62)}</g>')
    svg.add("".join(f'<path class="s" style="animation-delay:-{n(k * .23)}s" d="M{150 - 18 * (k % 3)},{404 + k * 13}h{80 + 22 * (k % 2)}" stroke="{c["neon"]}" stroke-width="3" stroke-linecap="round"/>' for k in range(5)))
    svg.add(place(ride("cub", c["paint"][0], c), 372, 476, 1.45))
    svg.text(500, 506, "Each tower is a week of my past year. Lit windows are the days I contributed.", 21, c["on_road"], "sans", "middle")
    svg.add("</g>")
    svg.save(theme, "hero")


def dashboard(stats, theme, c):
    s, w, h = stats["streak"], 1000, 344
    top = next((m for m in (30, 50, 100, 150, 200, 365, 500, 730, 1000) if m > s["days"]), s["days"] + 100)
    svg = Svg(w, h, f"Current streak: {s['days']} days, longest {s['longest']}. {sum(stats['contributions'].values())} contributions in all years, {stats['repos']} repositories, "
              f"{stats['year_total']} contributions in the past year.",
              "@keyframes on{from{opacity:0}}.o{animation:on .25s linear backwards}@keyframes needle{from{transform:rotate(-230deg)}}"
              ".n{animation:needle 2.2s cubic-bezier(.3,.9,.4,1) backwards}")
    svg.add(f'<rect width="{w}" height="{h}" rx="18" fill="{c["panel"]}"/>')
    cx, cy, r, sweep, start = 232, 190, 158, 230, 155
    groups = {}
    for i in range(top):
        a1, a2 = (math.radians(start + sweep * (i + e) / top) for e in (.14, .86))
        p = lambda rr, a: f"{n(cx + rr * math.cos(a))},{n(cy + rr * math.sin(a))}"
        on = i < s["days"]
        key = (on, i * 20 // top)
        groups[key] = groups.get(key, "") + f"M{p(r - 24, a1)}L{p(r, a1)}L{p(r, a2)}L{p(r - 24, a2)}Z"
    for (on, k), d in sorted(groups.items()):
        svg.add(f'<path d="{d}" fill="{(c["amber"] if k >= 18 else c["neon"]) if on else c["off"]}"' + (f' class="o" style="animation-delay:{n(k * .11)}s"' if on else "") + "/>")
    a = start + sweep * min(1, s["days"] / top)
    svg.add(f'<g transform="translate({cx} {cy}) rotate({n(a)})"><g class="n" style="animation-name:needle"><path d="M{r - 62},-5L{r - 28},0L{r - 62},5Z" fill="{c["amber"]}"/></g></g>')
    svg.text(cx, cy + 22, str(s["days"]), 66 if s["days"] < 1000 else 50, c["ink"], "display", "middle")
    svg.text(cx, cy + 60, "day in a row" if s["days"] == 1 else "days in a row", 27, c["ink"], "bold", "middle")
    if s["days"]:
        since = datetime.date.fromisoformat(s["since"])
        svg.text(cx, 318, f"Since {since.day} {since:%B}" + (", my longest yet" if s["days"] >= s["longest"] else f", longest {s['longest']}"), 23, c["soft"], "sans", "middle")
    for i, (value, label) in enumerate(((sum(stats["contributions"].values()), "all contributions"), (stats["year_total"], "in the past year"), (stats["repos"], "repositories with my code"))):
        y = 26 + i * 90
        digits = f"{value:,}"
        x = 470
        for ch in digits:  # одометр
            if ch == ",":
                x += 9
                continue
            svg.add(f'<rect x="{n(x)}" y="{y}" width="46" height="68" rx="7" fill="{c["road"]}"/>')
            svg.text(x + 23, y + 49, ch, 38, c["on_road"], "display", "middle")
            x += 50
        svg.text(x + 14, y + 44, label, 25, c["ink"])
    day = datetime.date.fromisoformat(stats["updated"])
    svg.text(470, 318, f"Updated {day.day} {day:%B %Y}", 23, c["soft"])
    svg.save(theme, "dashboard")


def years(stats, theme, c):
    rows = list(stats["contributions"].items())[::-1][:7]
    lane, w = 70, 1000
    h = lane * len(rows) + 12
    svg = Svg(w, h, "Contributions by year: " + ", ".join(f"{y}: {v}" for y, v in rows),
              SPIN + BOB + HOVER + "@keyframes drive{from{transform:translateX(var(--d))}}.r{animation:drive 2.4s cubic-bezier(.2,.8,.3,1) backwards}"
              "@keyframes trail{from{transform:scaleX(0)}}.t{animation:trail 2.4s cubic-bezier(.2,.8,.3,1) backwards;transform-box:fill-box;transform-origin:0 50%}")
    svg.gradient("trail", c["neon"], c["neon"], .05, .85, down=False)
    svg.gradient("beam", c["amber"], c["amber"], .5, 0, down=False)
    best = max(v for _, v in rows)
    svg.add(f'<rect width="{w}" height="{h}" rx="18" fill="{c["road"]}"/>')
    for i, (y, v) in enumerate(rows):
        ground, run = 6 + lane * (i + 1) - 14, 560 * v / best
        if i:
            svg.add(f'<path d="M150,{6 + lane * i}H850" stroke="{c["dash"]}" stroke-width="2" stroke-dasharray="26 22" opacity=".4"/>')
        svg.text(28, ground - 8, y, 25, c["on_road"], "display")
        if run > 3:
            svg.add(f'<rect class="t" x="150" y="{ground - 27}" width="{n(run)}" height="15" rx="3" fill="url(#trail)"/>')
        kind = ("cub", "racer", "hover", "truck")[i % 4]
        svg.add(f'<g class="r" style="--d:{n(-run)}px">{place(ride(kind, c["paint"][(0, 1, 5, 4, 2, 3)[i % 6]], c), 196 + run, ground, .74)}</g>')
        svg.text(972, ground - 8, f"{v:,}", 25, c["on_road"], "display", "end")
    svg.save(theme, "years")


def languages(stats, theme, c):
    langs, w, h, ground = stats["languages"], 1000, 262, 142
    svg = Svg(w, h, "Languages by share of changed lines: " + ", ".join(f"{k} {v}%" for k, v in langs), SPIN + BOB + DASH)
    svg.gradient("beam", c["amber"], c["amber"], .55, 0, down=False)
    svg.add(f'<rect width="{w}" height="{h}" rx="18" fill="{c["panel"]}"/><path d="M0,104H{w}V158H0Z" fill="{c["road"]}"/>', dashes(0, w, 151, c, 3))
    x, unit = 846, 8.0  # прицеп языка: 8 единиц длины на процент
    cab = (f'<path d="M-40,-12V-88Q-10,-92 12,-74L34,-44L44,-38V-12Z" fill="{c["paint"][3]}"/><path d="M-8,-80Q6,-78 14,-67L27,-47H-8Z" fill="{c["glass"]}"/>'
           f'<path d="M-40,-30H42" stroke="{c["neon"]}" stroke-width="3"/><rect x="38" y="-32" width="7" height="8" rx="2" fill="{c["amber"]}"/>'
           f'<path d="M45,-28L130,-44V0L45,-22Z" fill="url(#beam)"/>')
    svg.add(f'<g transform="translate({x + 44} {ground})"><g class="b">{cab}</g>{wheel(-22, c, 13)}{wheel(24, c, 13)}</g>')
    for i, (name, share) in enumerate(langs):
        size = unit * share
        x -= size
        svg.add(f'<rect x="{n(x + 1.5)}" y="{ground - 96}" width="{n(max(size - 3, 2))}" height="80" rx="{n(min(6, size / 4))}" fill="{c["cargo"][i % 7]}"/>')
        if size > 60:
            svg.add("".join(f'<path d="M{n(x + size * k / 8)},{ground - 86}v60" stroke="{c["road"]}" stroke-width="2" opacity=".16"/>' for k in range(1, 8)))
            for at in (x + 24, x + size - 24):
                svg.add(f'<g transform="translate({n(at)} {ground})">{wheel(0, c, 11)}</g>')
        elif size > 24:
            svg.add(f'<g transform="translate({n(x + size / 2)} {ground})">{wheel(0, c, 11)}</g>')
    slot = (w - 40) / len(langs)
    for i, (name, share) in enumerate(langs):
        at = 28 + slot * i
        svg.add(f'<rect x="{n(at)}" y="180" width="{n(slot - 18)}" height="7" rx="3.5" fill="{c["cargo"][i % 7]}"/>')
        svg.text(at, 215, name, min(24, 24 * (slot - 20) / width(name, 24, "bold")), c["ink"], "bold")
        svg.text(at, 243, f"{share:g}%", 24, c["soft"])
    svg.save(theme, "languages")


def riders(people, theme, c):
    total, people = len(people), people[-MAX_RIDERS:]
    lanes = max(1, math.ceil(len(people) / PER_LANE))
    w, top, lane, night, rnd = 1000, 150, 122, theme == "night", random.Random(17)
    h = top + lanes * lane + 10
    svg = Svg(w, h, f"Visitors on the road, {total}: " + ", ".join(p["user"] for p in people),
              DASH + SPIN + BOB + HOVER + "@keyframes drift{0%,100%{transform:translateX(-13px)}50%{transform:translateX(15px)}}.m{animation:drift 6s ease-in-out infinite}")
    svg.gradient("beam", c["amber"], c["amber"], .5, 0, down=False)
    sky(svg, c, night, rnd, 90, (904, 56), 25)
    svg.add(skyline(rnd, w, top, 18, 66, c["far"]), skyline(rnd, w, top, 8, 38, c["towers"][0]))
    svg.text(30, 58, f"{total} {'driver' if total == 1 else 'drivers'} on the road", 31, c["ink"], "display")
    svg.add(f'<rect y="{top}" width="{w}" height="{h - top}" fill="{c["road"]}"/><rect y="{top}" width="{w}" height="4" fill="{c["rail"]}"/>')
    for i in range(1, lanes):
        svg.add(dashes(0, w, top + i * lane, c, 3))
    for i, p in enumerate(people):
        row, col = divmod(i, PER_LANE)
        here = min(PER_LANE, len(people) - row * PER_LANE)
        own = random.Random(p["user"].lower())
        x, y = w / here * (col + .5), top + row * lane + 82
        paint = c["paint"][own.randrange(len(c["paint"]))]
        name = p["user"] if len(p["user"]) <= 17 else p["user"][:16] + "..."
        svg.add(f'<g class="m" style="animation-duration:{n(own.uniform(4.5, 8))}s;animation-delay:-{n(own.uniform(0, 6))}s">', place(ride(p["kind"], paint, c), x, y, 1))
        svg.text(x, y + 27, name, min(21, 21 * 172 / max(172, width(name, 21, "bold"))), c["on_road"], "bold", "middle")
        svg.add("</g>")
    svg.add("</g>")
    svg.save(theme, "riders")


def buttons(theme, c):
    for i, (kind, label) in enumerate(KINDS.items()):
        svg = Svg(240, 170, f"Join with a {label.lower()}", SPIN + BOB + HOVER)
        svg.gradient("beam", c["amber"], c["amber"], .5, 0, down=False)
        svg.add(f'<rect x="1.5" y="1.5" width="237" height="167" rx="16" fill="{c["road"]}" stroke="{c["rail"]}" stroke-width="3"/>',
                place(ride(kind, c["paint"][(0, 4, 5, 1)[i]], c, beam=False), 120, 108, 1.3))
        svg.text(120, 148, label, 28, c["on_road"], "bold", "middle")
        svg.save(theme, "ride-" + kind)


def load(name):
    with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f:
        return json.load(f)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what not in ("all", "stats", "riders"):
        sys.exit(__doc__)
    for theme, c in THEMES.items():
        if what != "stats":
            riders(load("riders.json"), theme, c)
        if what != "riders":
            stats = load("stats.json")
            for draw in (hero, dashboard, years, languages):
                draw(stats, theme, c)
            buttons(theme, c)


if __name__ == "__main__":
    main()
