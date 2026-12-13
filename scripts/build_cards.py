#!/usr/bin/env python3
"""Build the animated Brutalist README cards from profile.json plus live GitHub / LeetCode / Codeforces data.

    python scripts/build_cards.py                       # variant from profile.json -> assets/*.svg
    python scripts/build_cards.py --variant ticket      # override the variant
    python scripts/build_cards.py --all-variants        # -> assets/<variant>/*.svg (for comparing)

Variants (same palette, different components): slab, ticket, grid.
Every SVG animates with SMIL only, so it plays inside a GitHub README <img>.
If a data source cannot be reached, the card that depends on it is left as it was.
"""
import datetime as dt
import itertools
import json
import math
import os
import random
import re
import sys
import urllib.request
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
SANS = "'Helvetica Neue',Helvetica,Arial,sans-serif"
GLYPHS = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789#$%*+=?/|{}[]~^"
BG, FG, MUTED, RED, NOISE = "#ffffff", "#000000", "#3d3d3d", "#2da4b3", "#9a9a9a"
HEAT = ["#ececec", "#c9c9c9", "#8c8c8c", "#3a3a3a", RED]
VARIANTS = ("slab", "ticket", "grid")
VARIANT = "slab"
rng = random.Random(7)
_ids = itertools.count()
DEFS = []


# ---------------------------------------------------------------- primitives
def uid(p="u"):
    return f"{p}{next(_ids)}"


def n(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def attr(s):
    return escape(str(s), {'"': "&quot;"})


def show(t, until=None):
    s = f'<set attributeName="visibility" to="visible" begin="{n(t)}s" fill="freeze"/>'
    if until is not None:
        s += f'<set attributeName="visibility" to="hidden" begin="{n(until)}s" fill="freeze"/>'
    return s


def ease(tag, name, frm, to, t, dur, spline="0.16 1 0.3 1", extra=""):
    return (f'<{tag} attributeName="{name}" from="{frm}" to="{to}" begin="{n(t)}s" dur="{n(dur)}s" '
            f'fill="freeze" calcMode="spline" keyTimes="0;1" keySplines="{spline}"{extra}/>')


TRANSLATE = ' type="translate"'


def wipe(inner, t, dur=0.32):
    """Hard left-to-right slice reveal of a group."""
    c = uid("c")
    DEFS.append(f'<clipPath id="{c}" clipPathUnits="objectBoundingBox"><rect x="-0.02" y="-0.2" width="0" height="1.4">'
                f'{ease("animate", "width", 0, 1.04, t, dur, "0.7 0 0.3 1")}</rect></clipPath>')
    return f'<g clip-path="url(#{c})">{inner}</g>'


def svg(w, h, label, body):
    defs = ['<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            '<rect width="2.2" height="6" fill="#000"/></pattern>'] + DEFS
    DEFS.clear()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{n(w)}" height="{n(h)}" viewBox="0 0 {n(w)} {n(h)}" role="img" aria-label="{attr(label)}">'
            f'<title>{escape(label)}</title><defs>{"".join(defs)}</defs>' + "".join(body) + "</svg>\n")


def text(x, y, s, size, fill=FG, font=SANS, weight=400, anchor="start", spacing=0, extra=""):
    return (f'<text x="{n(x)}" y="{n(y)}" font-family="{attr(font)}" font-size="{n(size)}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" letter-spacing="{n(spacing)}" {extra}>{s}</text>')


def label(x, y, s, fill=MUTED, anchor="start", size=10.5):
    return text(x, y, escape(s.upper()), size, fill, SANS, 700, anchor, 1.4)


def decrypt(x, y, s, t0, size, fill, weight=400, frames=8, step=0.045):
    """Text that resolves left to right out of random glyphs."""
    out = []
    base = (f'font-family="{attr(MONO)}" font-size="{n(size)}" font-weight="{weight}" fill="{fill}" '
            f'visibility="hidden" xml:space="preserve"')
    for k in range(frames):
        r = math.ceil(len(s) * k / frames)
        junk = "".join(c if c == " " else rng.choice(GLYPHS) for c in s[r:])
        out.append(f'<text x="{n(x)}" y="{n(y)}" {base}>{escape(s[:r])}<tspan fill="{NOISE}">{escape(junk)}</tspan>'
                   f'{show(t0 + k * step, t0 + (k + 1) * step)}</text>')
    out.append(f'<text x="{n(x)}" y="{n(y)}" {base}>{escape(s)}{show(t0 + frames * step)}</text>')
    return "".join(out), t0 + frames * step


def odometer(x, y, value, t, size, fill=FG, dur=1.6):
    """Digits roll into place like a mechanical counter; higher digits spin further."""
    s = f"{value:,}" if isinstance(value, int) else str(value)
    dw, lh = 0.556 * size, size * 1.15
    slots = [dw if c.isdigit() else dw * 0.5 for c in s]
    c = uid("o")
    DEFS.append(f'<clipPath id="{c}"><rect x="{n(x - 2)}" y="{n(y - size * 0.86)}" width="{n(sum(slots) + 4)}" '
                f'height="{n(size * 1.02)}"/></clipPath>')
    out, cx, digits, di = [], x, sum(ch.isdigit() for ch in s), 0
    for ch, w in zip(s, slots):
        mid = cx + w / 2
        if ch.isdigit():
            target = (digits - di) * 10 + int(ch)
            col = "".join(text(mid, y + k * lh, str(k % 10), size, fill, SANS, 900, "middle") for k in range(target + 1))
            out.append(f'<g>{ease("animateTransform", "transform", "0 0", f"0 {n(-target * lh)}", t + di * 0.05, dur, "0.2 0.7 0.1 1", TRANSLATE)}{col}</g>')
            di += 1
        else:
            out.append(text(mid, y, escape(ch), size, fill, SANS, 900, "middle"))
        cx += w
    return f'<g clip-path="url(#{c})">{"".join(out)}</g>'


def cursor(t, color=RED):
    return (f'<tspan fill="{color}" visibility="hidden">▋{show(t)}'
            f'<animate attributeName="visibility" values="visible;hidden" calcMode="discrete" dur="1.1s" '
            f'begin="{n(t)}s" repeatCount="indefinite"/></tspan>')


def typed(s, t0, speed=0.04):
    return "".join(f'<tspan visibility="hidden">{escape(ch)}{show(t0 + i * speed)}</tspan>'
                   for i, ch in enumerate(s)), t0 + len(s) * speed


def barcode(x, y, w, h, seed, t):
    """Bars that drop in one after another, generated from a string."""
    r = random.Random(seed)
    out, cx, i = [], x, 0
    while cx < x + w:
        bw = r.choice([1, 1, 2, 2, 3, 4])
        if cx + bw > x + w:
            break
        out.append(f'<rect x="{n(cx)}" y="{n(y)}" width="{bw}" height="0" fill="{FG}">'
                   f'{ease("animate", "height", 0, n(h), t + i * 0.012, 0.25)}</rect>')
        cx += bw + r.choice([1, 2, 2, 3])
        i += 1
    return "".join(out)


def ticker(x, y, w, h, items, t):
    """A black band with a seamless scrolling line of text."""
    s = "   ■   ".join(i.upper() for i in items) + "   ■   "
    L = len(s) * 7.4
    c = uid("tk")
    DEFS.append(f'<clipPath id="{c}"><rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}"/></clipPath>')
    copies = "".join(text(x + 12 + k * L, y + h / 2 + 4, escape(s), 11.5, "#fff", MONO, 700, extra=
                          f'textLength="{n(L)}" lengthAdjust="spacing" xml:space="preserve"') for k in range(3))
    return (f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" fill="{FG}"/>'
            f'<g clip-path="url(#{c})"><g><animateTransform attributeName="transform" type="translate" from="0 0" '
            f'to="{n(-L)} 0" dur="{n(L / 45)}s" begin="{n(t)}s" repeatCount="indefinite"/>{copies}</g></g>')


def cross(x, y):
    return (f'<g stroke="{FG}" stroke-width="1.2" fill="none"><line x1="{n(x - 7)}" y1="{n(y)}" x2="{n(x + 7)}" y2="{n(y)}"/>'
            f'<line x1="{n(x)}" y1="{n(y - 7)}" x2="{n(x)}" y2="{n(y + 7)}"/><circle cx="{n(x)}" cy="{n(y)}" r="3.5"/></g>')


def tape(x, y, s, t, size=11.5):
    """A red label slapped on at a slight angle."""
    w = len(s) * (size * 0.6 + 1.2) + 20
    return (f'<g transform="rotate(-2.5 {n(x)} {n(y)})"><g><animateTransform attributeName="transform" type="rotate" '
            f'values="-9 {n(x)} {n(y)};1 {n(x)} {n(y)};0 {n(x)} {n(y)}" keyTimes="0;.7;1" begin="{n(t)}s" dur=".35s" fill="freeze"/>'
            + wipe(f'<rect x="{n(x)}" y="{n(y - 15)}" width="{n(w)}" height="22" fill="{RED}"/>'
                   + text(x + 10, y + 0.5, escape(s.upper()), size, "#fff", MONO, 700, spacing=1.2), t, 0.2)
            + "</g></g>")


def notch_mask(W, H, points, r=10):
    m = uid("nm")
    holes = "".join(f'<circle cx="{n(px)}" cy="{n(py)}" r="{r}" fill="#000"/>' for px, py in points)
    DEFS.append(f'<mask id="{m}" maskUnits="userSpaceOnUse" x="-20" y="-20" width="{W + 40}" height="{H + 40}">'
                f'<rect x="-20" y="-20" width="{W + 40}" height="{H + 40}" fill="#fff"/>{holes}</mask>')
    return m


def ticket_shape(x, y, w, h, notches, sw=2.5):
    """Rectangle with round bites taken out at `notches` (in absolute coords)."""
    m = notch_mask(x + w + 20, y + h + 20, notches)
    arcs = "".join(f'<circle cx="{n(px)}" cy="{n(py)}" r="10" fill="none" stroke="{FG}" stroke-width="{sw}"/>'
                   for px, py in notches)
    c = uid("tc")
    DEFS.append(f'<clipPath id="{c}"><rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}"/></clipPath>')
    return (f'<g mask="url(#{m})"><rect x="{n(x + sw / 2)}" y="{n(y + sw / 2)}" width="{n(w - sw)}" height="{n(h - sw)}" '
            f'fill="{BG}" stroke="{FG}" stroke-width="{sw}"/></g><g clip-path="url(#{c})">{arcs}</g>')


# ---------------------------------------------------------------- card chrome per variant
def frame(W, H, name, idx):
    """Card chrome. Content goes below y=56 and left of x=W-30."""
    if VARIANT == "slab":
        w, h = W - 6, H - 6
        return (f'<rect x="6" y="6" width="{w}" height="{h}" fill="{FG}"/>'
                f'<rect x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" fill="{BG}" stroke="{FG}" stroke-width="3"/>'
                f'<rect x="1.5" y="1.5" width="{w - 3}" height="32" fill="{FG}"/>'
                + label(18, 22, name, "#fff", size=11.5) + label(w - 40, 22, idx, "#fff", "end", 11.5)
                + f'<rect x="{w - 30}" y="9" width="16" height="16" fill="{RED}"/>')
    if VARIANT == "ticket":
        return (ticket_shape(0, 0, W, H, [(0, 46), (W, 46)])
                + f'<line x1="16" y1="46" x2="{W - 16}" y2="46" stroke="{FG}" stroke-width="2" stroke-dasharray="3 5"/>'
                + label(24, 31, name, FG, size=11.5)
                + text(W - 136, 31, f"No. {escape(idx)}", 11, FG, MONO, 700, "end")
                + barcode(W - 124, 15, 100, 20, name, 0.1))
    # grid
    return (f'<rect width="{W}" height="{H}" fill="{BG}"/><rect x="{W - 14}" width="14" height="{H}" fill="url(#hatch)"/>'
            f'<line x1="{W - 14}" y1="0" x2="{W - 14}" y2="{H}" stroke="{FG}" stroke-width="1.5"/>'
            f'<rect width="{W - 14}" height="4" fill="{FG}"/>'
            + cross(13, 17) + cross(W - 29, H - 14) + cross(13, H - 14)
            + tape(30, 30, name, 0.1)
            + text(W - 34, 31, "§" + escape(idx), 12, FG, SANS, 900, "end"))


def heading(title, idx):
    W = 860
    if VARIANT == "slab":
        H = 64
        body = [f'<rect x="6" y="6" width="{W - 6}" height="{H - 6}" fill="{FG}"/>',
                wipe(f'<rect x="1.5" y="1.5" width="{W - 9}" height="{H - 9}" fill="{FG}" stroke="{FG}" stroke-width="3"/>'
                     + text(24, 38, escape(title.upper()), 24, "#fff", SANS, 900, spacing=0.5), 0.1, 0.4),
                f'<g visibility="hidden">{show(0.45)}<rect x="{W - 84}" y="1.5" width="69" height="{H - 9}" fill="{RED}"/>'
                + text(W - 49.5, 39, escape(idx), 24, "#fff", SANS, 900, "middle") + "</g>"]
    elif VARIANT == "ticket":
        H = 64
        body = [ticket_shape(0, 0, W, H, [(0, H / 2), (W, H / 2)]),
                f'<line x1="{W - 184}" y1="12" x2="{W - 184}" y2="{H - 12}" stroke="{FG}" stroke-width="2" stroke-dasharray="3 5"/>',
                text(26, 39, f"No.\u00a0{escape(idx)}", 13, RED, MONO, 700),
                wipe(text(96, 42, escape(title.upper()), 24, FG, SANS, 900, spacing=0.5), 0.15, 0.4),
                barcode(W - 164, 18, 136, 28, title, 0.3)]
    else:
        H = 100
        ticks = "".join(f'<line x1="{x}" y1="84" x2="{x}" y2="{84 + (9 if (x - 16) % 100 == 0 else 4)}" stroke="{FG}"/>'
                        for x in range(16, W - 29, 20))
        body = [f'<rect width="{W}" height="{H}" fill="{BG}"/><rect x="{W - 14}" width="14" height="{H}" fill="url(#hatch)"/>'
                f'<line x1="{W - 14}" y1="0" x2="{W - 14}" y2="{H}" stroke="{FG}" stroke-width="1.5"/>',
                wipe(text(16, 72, escape(title.upper()), 44, FG, SANS, 900, spacing=-1.5), 0.15, 0.45),
                tape(20, 26, "\u00a7" + idx, 0.5, 11),
                f'<rect x="16" y="83" width="{W - 46}" height="1.5" fill="{FG}"/>' + ticks]
    return svg(W, H, title, body)


# ---------------------------------------------------------------- data
def http_json(url, payload=None, headers=None):
    h = {"User-Agent": "Mozilla/5.0 (readme-cards)", "Content-Type": "application/json"}
    h.update(headers or {})
    body = json.dumps(payload).encode() if payload is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=30) as r:
        return json.load(r)


def streaks(days):
    """(current, longest) run of consecutive days in a set of dates."""
    if not days:
        return 0, 0
    ds = sorted(days)
    best = cur = 1
    for a, b in zip(ds, ds[1:]):
        cur = cur + 1 if (b - a).days == 1 else 1
        best = max(best, cur)
    d = dt.datetime.now(dt.timezone.utc).date()
    if d not in days:
        d -= dt.timedelta(days=1)
    now = 0
    while d in days:
        now += 1
        d -= dt.timedelta(days=1)
    return now, best


def fetch_github(login):
    out = {"repos": None, "stars": None, "contributions": None}
    token = os.environ.get("GITHUB_TOKEN")
    try:
        if token:
            q = """query($login:String!,$after:String){user(login:$login){
              contributionsCollection{contributionCalendar{totalContributions}}
              repositories(ownerAffiliations:OWNER,privacy:PUBLIC,first:100,after:$after){
                totalCount pageInfo{hasNextPage endCursor} nodes{stargazerCount}}}}"""
            stars, after = 0, None
            while True:
                d = http_json("https://api.github.com/graphql", {"query": q, "variables": {"login": login, "after": after}},
                              {"Authorization": f"bearer {token}"})["data"]["user"]
                repos = d["repositories"]
                stars += sum(r["stargazerCount"] for r in repos["nodes"])
                if not repos["pageInfo"]["hasNextPage"]:
                    break
                after = repos["pageInfo"]["endCursor"]
            out.update(repos=repos["totalCount"], stars=stars,
                       contributions=d["contributionsCollection"]["contributionCalendar"]["totalContributions"])
        else:
            u = http_json(f"https://api.github.com/users/{login}")
            repos = http_json(f"https://api.github.com/users/{login}/repos?per_page=100&type=owner")
            out.update(repos=u["public_repos"], stars=sum(r["stargazers_count"] for r in repos))
    except Exception as e:
        print(f"github: {e}", file=sys.stderr)
    return out


LC_QUERY = """query($u:String!){
  allQuestionsCount{difficulty count}
  matchedUser(username:$u){
    profile{ranking}
    submitStatsGlobal{acSubmissionNum{difficulty count}}
    userCalendar{submissionCalendar totalActiveDays streak}
  }
  userContestRanking(username:$u){rating globalRanking topPercentage attendedContestsCount badge{name}}
  userContestRankingHistory(username:$u){attended rating ranking contest{title startTime}}
}"""


def lc_contest(d):
    r = d.get("userContestRanking")
    rows = [h for h in (d.get("userContestRankingHistory") or []) if h["attended"]]
    hist, prev = [], 1500
    for h in rows:
        v = round(h["rating"])
        hist.append((dt.datetime.fromtimestamp(h["contest"]["startTime"], dt.timezone.utc).date(), v,
                     h["contest"]["title"], v - prev))
        prev = v
    return {"rating": round(r["rating"]) if r else None, "global": r and r["globalRanking"],
            "top": r and r["topPercentage"], "badge": r and (r.get("badge") or {}).get("name"), "history": hist}


def fetch_leetcode(user):
    try:
        d = http_json("https://leetcode.com/graphql", {"query": LC_QUERY, "variables": {"u": user}},
                      {"Referer": f"https://leetcode.com/u/{user}/"})["data"]
        mu = d["matchedUser"]
        cal = json.loads(mu["userCalendar"]["submissionCalendar"] or "{}")
        counts = {dt.datetime.fromtimestamp(int(k), dt.timezone.utc).date(): v for k, v in cal.items()}
        now, best = streaks({k for k, v in counts.items() if v})
        return {"user": user, "ranking": mu["profile"]["ranking"],
                "solved": {q["difficulty"]: q["count"] for q in mu["submitStatsGlobal"]["acSubmissionNum"]},
                "totals": {q["difficulty"]: q["count"] for q in d["allQuestionsCount"]},
                "calendar": counts, "streak": now,
                "max_streak": max(best, mu["userCalendar"].get("streak") or 0),
                "contest": lc_contest(d)}
    except Exception as e:
        print(f"leetcode: {e}", file=sys.stderr)
        return None


def fetch_codeforces(handle):
    try:
        info = http_json(f"https://codeforces.com/api/user.info?handles={handle}")["result"][0]
        hist = http_json(f"https://codeforces.com/api/user.rating?handle={handle}")["result"]
        subs = http_json(f"https://codeforces.com/api/user.status?handle={handle}&from=1&count=10000")["result"]
    except Exception as e:
        print(f"codeforces: {e}", file=sys.stderr)
        return None
    solved = {}
    counts = {}
    for s in subs:
        day = dt.datetime.fromtimestamp(s["creationTimeSeconds"], dt.timezone.utc).date()
        counts[day] = counts.get(day, 0) + 1
        if s.get("verdict") == "OK":
            pr = s["problem"]
            solved[(pr.get("contestId"), pr["index"])] = pr.get("rating")
    buckets = {"800–1000": 0, "1100–1400": 0, "1500+": 0}
    for r in solved.values():
        if r is None:
            continue
        buckets["800–1000" if r <= 1000 else "1100–1400" if r <= 1400 else "1500+"] += 1
    now, best = streaks(set(counts))
    return {"handle": handle, "rating": info.get("rating"), "max_rating": info.get("maxRating"),
            "rank": info.get("rank", "unrated"), "solved": len(solved), "buckets": buckets,
            "calendar": counts, "streak": now, "max_streak": best,
            "history": [(dt.datetime.fromtimestamp(h["ratingUpdateTimeSeconds"], dt.timezone.utc).date(), h["newRating"],
                         h["contestName"], h["newRating"] - h["oldRating"]) for h in hist]}


# ---------------------------------------------------------------- intro
def kinetic_name(x, y, s, size):
    """Name cut into three horizontal slices that fly in from opposite sides, snap into register,
    then twitch out of register every few seconds."""
    top = y - size * 0.74
    cuts = [top - 4, top + size * 0.24, top + size * 0.5, y + 6]
    offsets, twitch = [-90, 120, -50], [7, -11, 4]
    body = f'{escape(s)}<tspan fill="{RED}">.</tspan>'
    out = []
    for i in range(3):
        c = uid("k")
        DEFS.append(f'<clipPath id="{c}"><rect x="0" y="{n(cuts[i])}" width="2000" height="{n(cuts[i + 1] - cuts[i])}"/></clipPath>')
        t = 0.15 + i * 0.11
        out.append(
            f'<g clip-path="url(#{c})"><g transform="translate({offsets[i]} 0)" opacity="0">'
            f'<animate attributeName="opacity" from="0" to="1" begin="{n(t)}s" dur="0.2s" fill="freeze"/>'
            f'{ease("animateTransform", "transform", f"{offsets[i]} 0", "0 0", t, 0.75, "0.7 0 0.1 1", TRANSLATE)}'
            f'<g><animateTransform attributeName="transform" type="translate" '
            f'values="0 0;0 0;{twitch[i]} 0;{twitch[i]} 0;0 0;0 0" keyTimes="0;.9;.903;.93;.933;1" dur="6s" '
            f'begin="2.2s" repeatCount="indefinite"/>{text(x, y, body, size, FG, SANS, 900, spacing=-2)}</g></g></g>')
    return "".join(out)


def plotter(x0, y0, w, h, t):
    """A pen plots a 3:4 Lissajous figure, holds, then the tail erases it; crosshairs track the pen."""
    cx, cy, ax, ay = x0 + w / 2, y0 + h / 2, w / 2 - 22, h / 2 - 26
    pts = [(cx + ax * math.sin(3 * u + math.pi / 2), cy + ay * math.sin(4 * u))
           for u in (i / 480 * 2 * math.pi for i in range(481))]
    d = "M" + " L".join(f"{n(px)} {n(py)}" for px, py in pts)
    pid, clip = uid("p"), uid("pc")
    DEFS.append(f'<clipPath id="{clip}"><rect x="{n(x0)}" y="{n(y0)}" width="{n(w)}" height="{n(h)}"/></clipPath>')
    box = {"slab": f'<rect x="{n(x0)}" y="{n(y0)}" width="{n(w)}" height="{n(h)}" fill="{BG}" stroke="{FG}" stroke-width="2"/>',
           "ticket": f'<rect x="{n(x0)}" y="{n(y0)}" width="{n(w)}" height="{n(h)}" fill="none" stroke="{FG}" stroke-width="2" stroke-dasharray="3 5"/>',
           "grid": cross(x0, y0) + cross(x0 + w, y0) + cross(x0, y0 + h) + cross(x0 + w, y0 + h)}[VARIANT]
    return (box
            + f'<path d="{d}" fill="none" stroke="{FG}" stroke-width="1" opacity=".12"/>'
            + f'<path id="{pid}" d="{d}" fill="none" stroke="{FG}" stroke-width="2.5" stroke-linejoin="round" pathLength="1" '
              f'stroke-dasharray="1 1" stroke-dashoffset="1"><animate attributeName="stroke-dashoffset" values="1;0;0;-1" '
              f'keyTimes="0;.5;.62;1" dur="9s" begin="{n(t)}s" repeatCount="indefinite"/></path>'
            + f'<g clip-path="url(#{clip})"><g visibility="hidden">{show(t)}'
              f'<animateMotion dur="9s" begin="{n(t)}s" repeatCount="indefinite" keyPoints="0;1;1;1" keyTimes="0;.5;.62;1" '
              f'calcMode="linear"><mpath href="#{pid}" xlink:href="#{pid}"/></animateMotion>'
              f'<line x1="-400" y1="0" x2="400" y2="0" stroke="{MUTED}" stroke-dasharray="2 3" opacity=".7"/>'
              f'<line x1="0" y1="-500" x2="0" y2="500" stroke="{MUTED}" stroke-dasharray="2 3" opacity=".7"/>'
              f'<rect x="-4.5" y="-4.5" width="9" height="9" fill="{RED}" stroke="{FG}" stroke-width="1.5"/></g></g>'
            + text(x0, y0 + h + 18, "FIG.1  x=sin(3t+π/2)  y=sin(4t)", 9.5, MUTED, MONO, spacing=0.5))


def build_intro(p, tokens):
    W, H = 860, 500

    def fill(s):
        return re.sub(r"\{(\w+)\}", lambda m: str(tokens.get(m.group(1), "—")), s)

    b = [frame(W, H, f"{p['name']} / profile", "01")]
    b.append(kinetic_name(26, 128, p["name"].upper(), 72))
    mk, t = decrypt(28, 164, f"{p['role']}  —  @{p['github']}", 0.9, 14, MUTED)
    b.append(mk)
    b.append(wipe(f'<rect x="28" y="188" width="542" height="2" fill="{FG}"/>', 1.0, 0.5))
    y0, step = 222, 25
    for i, r in enumerate(p["facts"]):
        y = y0 + i * step
        tr = 1.2 + i * 0.11
        b.append(wipe(label(28, y, r["key"]), tr, 0.2))
        mk, t = decrypt(150, y, fill(r["value"]), tr + 0.05, 13.5, RED if r.get("accent") else FG)
        b.append(mk)
    b.append(plotter(604, 70, 222, 372, 0.6))

    yb = y0 + len(p["facts"]) * step - 4
    t += 0.2
    if VARIANT == "slab":
        mk, te = typed(fill(p["now"]), t + 0.2)
        b.append(wipe(f'<rect x="28" y="{yb}" width="58" height="24" fill="{RED}"/>'
                      + text(57, yb + 16.5, "NOW", 12, "#fff", MONO, 700, "middle", 1), t, 0.2))
        b.append(text(98, yb + 17, mk + " " + cursor(te), 13, FG, MONO, 700, extra='xml:space="preserve"'))
    elif VARIANT == "ticket":
        b.append(barcode(28, yb, 200, 26, p["github"], t))
        mk, te = typed(fill(p["now"]), t + 0.4)
        b.append(text(240, yb + 17, mk + " " + cursor(te), 11.5, FG, MONO, 700, extra='xml:space="preserve"'))
    else:
        items = [fill(p["now"]), fill(p["facts"][0]["value"]), "LeetCode " + fill("{lc_solved} solved"),
                 "Codeforces " + fill("{cf_rating}"), "@" + p["github"]]
        b.append(wipe(ticker(28, yb, 542, 26, items, t), t, 0.4))
    return svg(W, H, f"{p['name']} — {p['role']}", b)


# ---------------------------------------------------------------- shared card parts
def bar(x, y, w, frac, color, t):
    return (f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="12" fill="{BG}" stroke="{FG}" stroke-width="2"/>'
            f'<rect x="{n(x)}" y="{n(y)}" width="0" height="12" fill="{color}" stroke="{FG}" stroke-width="2">'
            + ease("animate", "width", 0, n(max(w * frac, 3)), t, 1.1) + "</rect>")


def heatmap(counts, x0, y0, t0, cols=52, pitch=7.4, cell=6):
    today = dt.datetime.now(dt.timezone.utc).date()
    first = today - dt.timedelta(days=(cols - 1) * 7 + (today.weekday() + 1) % 7)
    busy = sorted(v for v in counts.values() if v)
    cuts = [busy[int(len(busy) * q)] for q in (0.25, 0.5, 0.8)] if busy else [1, 1, 1]
    out, subs = [], 0
    for col in range(cols):
        cells = []
        for row in range(7):
            d = first + dt.timedelta(days=col * 7 + row)
            if d > today:
                continue
            v = counts.get(d, 0)
            subs += v
            lvl = 0 if v == 0 else 1 + sum(v >= c for c in cuts) if len(busy) > 3 else (2 if v else 0)
            cells.append(f'<rect x="{n(x0 + col * pitch)}" y="{n(y0 + row * pitch)}" width="{cell}" height="{cell}" fill="{HEAT[lvl]}"/>')
        out.append(wipe("".join(cells), t0 + col * 0.018, 0.15))
    return "".join(out), subs


def stat_card(W, H, name, idx, solved, sub1, sub2, rows, counts, streak, max_streak, label_):
    b = [frame(W, H, name, idx)]
    b.append(odometer(24, 120, solved, 0.3, 58))
    b.append(wipe(label(26, 144, sub1) + label(26, 162, sub2, FG), 0.5))
    bx, bw = 224, W - 30 - 224
    for i, (key, count, frac, right, color) in enumerate(rows):
        y = 76 + i * 34
        b.append(wipe(label(bx, y, key, FG) + text(bx + bw, y, right, 11, FG, MONO, anchor="end"), 0.4 + i * 0.12))
        b.append(bar(bx, y + 7, bw, frac, color, 0.6 + i * 0.15))
    x0 = (W - 6 - 52 * 7.4) / 2
    mk, subs = heatmap(counts, x0, 190, 1.0)
    b.append(mk)
    b.append(text(x0, H - 24, f"{subs:,} submissions / yr", 10.5, MUTED, MONO))
    b.append(text(W - 30, H - 24, f'streak <tspan font-weight="700" fill="{RED}">{streak}d</tspan> · max '
                  f'<tspan font-weight="700" fill="{FG}">{max_streak}d</tspan>', 10.5, MUTED, MONO, anchor="end"))
    return svg(W, H, label_, b)


def build_leetcode(lc):
    total = lc["totals"].get("All") or sum(lc["totals"].values())
    rows = []
    for key, color in (("Easy", "url(#hatch)"), ("Medium", FG), ("Hard", RED)):
        s, tot = lc["solved"].get(key, 0), lc["totals"].get(key, 1)
        rows.append((key, s, s / max(tot, 1), f'{s:,}<tspan fill="{MUTED}"> / {tot:,}</tspan>', color))
    return stat_card(440, 310, "leetcode", "03.A", lc["solved"].get("All", 0), f"solved of {total:,}",
                     f"rank #{lc['ranking']:,}", rows, lc["calendar"], lc["streak"], lc["max_streak"],
                     f"LeetCode: {lc['solved'].get('All', 0)} solved")


def build_codeforces(cf):
    top = max(cf["buckets"].values()) or 1
    rows = [(k, v, v / top, f"{v:,}", c) for (k, v), c in zip(cf["buckets"].items(), ("url(#hatch)", FG, RED))]
    rating = f"rating {cf['rating']}" if cf["rating"] else "unrated"
    return stat_card(440, 310, "codeforces", "03.B", cf["solved"], f"solved · {rating}",
                     f"{cf['rank']} · max {cf['max_rating'] or '—'}", rows, cf["calendar"], cf["streak"],
                     cf["max_streak"], f"Codeforces: {cf['solved']} solved")


CF_TIERS = [(1200, "pupil"), (1400, "specialist"), (1600, "expert"), (1900, "candidate master"), (2100, "master"),
            (2300, "intl master"), (2400, "grandmaster")]


def build_rating(name, idx, rating, sub1, sub2, hist, tiers, empty):
    W, H = 440, 310
    b = [frame(W, H, name, idx)]
    if not hist:
        b.append(text(24, 120, "\u2014", 58, "#c9c9c9", SANS, 900) if rating is None else odometer(24, 120, rating, 0.3, 58))
        b.append(wipe(label(26, 144, "unrated") + label(26, 162, empty, FG), 0.5))
        L, R, Tp, B = 24, W - 70, 190, 262
        for i in range(4):
            y = Tp + i * (B - Tp) / 3
            b.append(f'<line x1="{L}" y1="{n(y)}" x2="{R}" y2="{n(y)}" stroke="{FG}" stroke-width=".8" stroke-dasharray="1 3"/>')
        b.append(f'<line x1="{L}" y1="{B}" x2="{R}" y2="{B}" stroke="{FG}" stroke-width="2.5" pathLength="1" '
                 f'stroke-dasharray="1" stroke-dashoffset="1">' + ease("animate", "stroke-dashoffset", 1, 0, 0.6, 1.2) + "</line>")
        b.append(f'<rect x="{R - 5}" y="{B - 5}" width="10" height="10" fill="{RED}" stroke="{FG}" stroke-width="2" visibility="hidden">'
                 f'{show(1.8)}<animate attributeName="visibility" values="visible;hidden" calcMode="discrete" dur="1.1s" '
                 f'begin="1.8s" repeatCount="indefinite"/></rect>')
        b.append(text(R - 10, B - 12, "AWAITING FIRST CONTEST", 9.5, MUTED, MONO, 700, "end", 1))
        return svg(W, H, f"{name}: unrated", b)
    b.append(odometer(24, 120, rating, 0.3, 58))
    b.append(wipe(label(26, 144, sub1, FG) + label(26, 162, sub2), 0.5))
    last = hist[-1]
    delta = f"{last[3]:+d}"
    dw = len(delta) * 8.4 + 16
    b.append(wipe(f'<rect x="{n(W - 30 - dw)}" y="74" width="{n(dw)}" height="22" fill="{RED if last[3] >= 0 else FG}"/>'
                  + text(W - 30 - dw / 2, 89.5, delta, 13, "#fff", MONO, 700, "middle")
                  + text(W - 30, 112, escape(last[2].replace("Codeforces ", "")[:30]), 9.5, MUTED, MONO, anchor="end"), 0.9))
    L, R, Tp, B = 24, W - 70, 184, 262
    vals = [h[1] for h in hist]
    lo, hi = math.floor((min(vals) - 40) / 100) * 100, math.ceil((max(vals) + 40) / 100) * 100
    hi = hi if hi > lo else lo + 100
    ystep = 100 if hi - lo <= 400 else 200 if hi - lo <= 800 else 400
    for v in range(lo, hi + 1, ystep):
        y = B - (v - lo) / (hi - lo) * (B - Tp)
        b.append(f'<line x1="{L}" y1="{n(y)}" x2="{R}" y2="{n(y)}" stroke="{FG}" stroke-width=".8" stroke-dasharray="1 3"/>'
                 + text(R + 8, y + 3.5, str(v), 9.5, MUTED, MONO))
    for v, tier in tiers:
        if lo < v < hi:
            y = B - (v - lo) / (hi - lo) * (B - Tp)
            b.append(f'<line x1="{L}" y1="{n(y)}" x2="{R}" y2="{n(y)}" stroke="{RED}" stroke-width="1.2"/>'
                     + text(L + 4, y - 4, tier.upper(), 9, RED, MONO, 700, spacing=1))
    k = len(hist)
    xs = [L + (R - L) / 2] if k == 1 else [L + 12 + i * (R - L - 24) / (k - 1) for i in range(k)]
    pts = [(x, B - (v - lo) / (hi - lo) * (B - Tp)) for x, v in zip(xs, vals)]
    real = "M" + " L".join(f"{n(x)} {n(y)}" for x, y in pts)
    flat = "M" + " L".join(f"{n(x)} {B}" for x, _ in pts)
    close = f" L{n(pts[-1][0])} {B} L{n(pts[0][0])} {B}Z"
    t0, dur = 0.7, 1.3
    b.append(f'<path d="{flat + close}" fill="url(#hatch)" opacity=".35">'
             + ease("animate", "d", flat + close, real + close, t0, dur, "0.65 0 0.2 1") + "</path>")
    b.append(f'<path d="{flat}" fill="none" stroke="{FG}" stroke-width="2.5" stroke-linejoin="round">'
             + ease("animate", "d", flat, real, t0, dur, "0.65 0 0.2 1") + "</path>")
    for i, (x, y) in enumerate(pts):
        s_ = 10 if i == k - 1 else 6
        b.append(f'<rect x="{n(x - s_ / 2)}" y="{n(y - s_ / 2)}" width="{s_}" height="{s_}" fill="{RED if i == k - 1 else BG}" '
                 f'stroke="{FG}" stroke-width="2" visibility="hidden">{show(t0 + dur + i * 0.05)}</rect>')
    b.append(text(L, B + 22, f"{hist[0][0]:%b %Y}".upper(), 9.5, MUTED, MONO)
             + text(R, B + 22, f"{hist[-1][0]:%b %Y}".upper(), 9.5, MUTED, MONO, anchor="end"))
    return svg(W, H, f"{name} {rating}", b)


LC_TIERS = [(1600, "top 25%"), (1850, "knight"), (2150, "guardian")]


def build_lc_rating(lc):
    c = lc["contest"]
    if c["rating"] is None:  # joined contests but LeetCode has not published a rating yet
        joined = len(c["history"])
        return build_rating("leetcode rating", "03.C", None, "", "", [], LC_TIERS,
                            f"{joined} contests joined \u00b7 rating pending" if joined else "0 contests yet")
    sub2 = f"top {c['top']}% \u00b7 global #{c['global']:,}" if c["top"] else ""
    return build_rating("leetcode rating", "03.C", c["rating"], f"{c['badge'] or 'contest rating'} \u00b7 {len(c['history'])} contests",
                        sub2, c["history"], LC_TIERS, "0 contests yet")


def build_cf_rating(cf):
    return build_rating("codeforces rating", "03.D", cf["rating"], f"{cf['rank']} \u00b7 max {cf['max_rating']}",
                        f"{len(cf['history'])} rated contests", cf["history"], CF_TIERS, "0 contests yet")


# ---------------------------------------------------------------- experience
def build_experience(items):
    W = 860
    current = ["present" in it["dates"].lower() for it in items]
    if VARIANT == "grid":
        cols = [(48, "role"), (340, "company"), (530, "when"), (716, "where")]
        H = 110 + len(items) * 46
        b = [frame(W, H, "positions held", "04")]
        b.append(wipe("".join(label(x, 82, k) for x, k in cols)
                      + f'<rect x="28" y="92" width="{W - 58}" height="2" fill="{FG}"/>', 0.3, 0.4))
        for i, it in enumerate(items):
            y = 126 + i * 46
            t = 0.6 + i * 0.25
            if current[i]:
                b.append(f'<rect x="28" y="{y - 11}" width="11" height="11" fill="{RED}" visibility="hidden">{show(t)}'
                         f'<animate attributeName="visibility" values="visible;hidden" calcMode="discrete" dur="1.2s" '
                         f'begin="{n(t)}s" repeatCount="indefinite"/></rect>')
            else:
                b.append(f'<rect x="28.75" y="{y - 10.25}" width="9.5" height="9.5" fill="none" stroke="{FG}" stroke-width="1.5"/>')
            mk, _ = decrypt(48, y, it["role"], t, 14.5, FG, 700)
            b.append(mk)
            b.append(wipe(text(340, y, escape(it["company"]), 13, RED if current[i] else FG, MONO, 700)
                          + text(530, y, escape(it["dates"]), 13, FG, MONO)
                          + text(716, y, escape(it["location"]), 13, FG, MONO), t + 0.1, 0.4))
            b.append(f'<line x1="28" y1="{y + 18}" x2="{W - 30}" y2="{y + 18}" stroke="{FG}" stroke-width="1" stroke-dasharray="1 3"/>')
        return svg(W, H, "Experience", b)

    cnt = max(len(items), 1)
    pad, gap = 24, 24
    cw = (W - 2 * pad - gap * (cnt - 1) - 12) / cnt
    if VARIANT == "slab":
        line_y, card_y, ch = 92, 118, 104
        H = card_y + ch + 30
        b = [frame(W, H, "positions held", "04")]
        b.append(f'<line x1="{pad}" y1="{line_y}" x2="{W - 36}" y2="{line_y}" stroke="{FG}" stroke-width="3" pathLength="1" '
                 f'stroke-dasharray="1" stroke-dashoffset="1">' + ease("animate", "stroke-dashoffset", 1, 0, 0.2, 1.2, "0.6 0 0.2 1") + "</line>")
        for i, it in enumerate(items):
            x = pad + i * (cw + gap)
            t = 0.3 + 1.0 * i / cnt
            b.append(f'<rect x="{n(x)}" y="{line_y - 5}" width="10" height="10" fill="{RED}" stroke="{FG}" stroke-width="2" '
                     f'visibility="hidden">{show(t)}</rect>')
            b.append(wipe(label(x + 18, line_y - 10, it["dates"], FG), t))
            b.append(f'<line x1="{n(x + 5)}" y1="{line_y + 5}" x2="{n(x + 5)}" y2="{card_y}" stroke="{FG}" stroke-width="3" '
                     f'pathLength="1" stroke-dasharray="1" stroke-dashoffset="1">' + ease("animate", "stroke-dashoffset", 1, 0, t + 0.1, 0.2) + "</line>")
            tc = t + 0.3
            g = (f'<rect x="{n(x + 5)}" y="{card_y + 5}" width="{n(cw)}" height="{ch}" fill="{FG}"/>'
                 f'<rect x="{n(x + 1)}" y="{card_y + 1}" width="{n(cw - 2)}" height="{ch - 2}" fill="{BG}" stroke="{FG}" stroke-width="2"/>')
            if current[i]:
                g += (f'<rect x="{n(x + cw - 64)}" y="{card_y + 14}" width="50" height="20" fill="{RED}"/>'
                      + text(x + cw - 39, card_y + 28, "NOW", 11, "#fff", MONO, 700, "middle", 1))
            b.append(wipe(g + text(x + 18, card_y + 58, "@ " + escape(it["company"]), 13, RED, MONO, 700)
                          + text(x + 18, card_y + 82, escape(it["location"].upper()), 11, MUTED, MONO, spacing=1), tc, 0.35))
            mk, _ = decrypt(x + 18, card_y + 34, it["role"], tc + 0.2, 16, FG, 700)
            b.append(mk)
        return svg(W, H, "Experience", b)

    # ticket
    card_y, ch, stub = 70, 112, 118
    H = card_y + ch + 24
    b = [frame(W, H, "positions held", "04")]
    for i, it in enumerate(items):
        x = pad + i * (cw + gap)
        t = 0.3 + i * 0.3
        px = x + cw - stub
        start, _, end = it["dates"].partition("–")
        g = (ticket_shape(x, card_y, cw, ch, [(px, card_y), (px, card_y + ch)])
             + f'<line x1="{n(px)}" y1="{card_y + 14}" x2="{n(px)}" y2="{card_y + ch - 14}" stroke="{FG}" stroke-width="2" stroke-dasharray="3 5"/>'
             + text(x + 18, card_y + 62, "@ " + escape(it["company"]), 13, RED, MONO, 700)
             + text(x + 18, card_y + 86, escape(it["location"].upper()), 11, MUTED, MONO, spacing=1)
             + text(px + 16, card_y + 34, escape(start.strip().upper()), 12, FG, MONO, 700)
             + text(px + 16, card_y + 52, "→ " + escape(end.strip().upper()), 12, FG, MONO, 700))
        if current[i]:
            g += (f'<rect x="{n(px + 16)}" y="{card_y + 70}" width="48" height="20" fill="{RED}"/>'
                  + text(px + 40, card_y + 84, "LIVE", 11, "#fff", MONO, 700, "middle", 1))
        else:
            g += barcode(px + 16, card_y + 68, stub - 32, 24, it["company"], t + 0.3)
        b.append(wipe(g, t, 0.4))
        mk, _ = decrypt(x + 18, card_y + 36, it["role"], t + 0.3, 16, FG, 700)
        b.append(mk)
    return svg(W, H, "Experience", b)


# ---------------------------------------------------------------- footer + contact buttons
def build_footer(s):
    W, H = 860, 64
    mk, t = typed(s, 0.4, 0.045)
    if VARIANT == "slab":
        bg = (f'<rect x="6" y="6" width="{W - 6}" height="{H - 6}" fill="{FG}"/><rect x="1.5" y="1.5" width="{W - 9}" '
              f'height="{H - 9}" fill="{BG}" stroke="{FG}" stroke-width="3"/>')
        cx = (W - 6) / 2
    elif VARIANT == "ticket":
        bg = ticket_shape(0, 0, W, H, [(0, H / 2), (W, H / 2)])
        cx = W / 2
    else:
        bg = (f'<rect width="{W}" height="{H}" fill="{BG}"/><rect x="{W - 14}" width="14" height="{H}" fill="url(#hatch)"/>'
              f'<rect width="{W - 14}" height="4" fill="{FG}"/>' + cross(13, H - 14) + cross(W - 29, H - 14))
        cx = (W - 14) / 2
    return svg(W, H, s, [bg, text(cx, 38, mk + " " + cursor(t), 14, FG, MONO, 700, "middle", extra='xml:space="preserve"')])


def build_button(name):
    w = int(len(name) * 9.6 + 70)
    h = 48
    arrow = (f'<g><animateTransform attributeName="transform" type="translate" values="0 0;3 -3;0 0;0 0" '
             f'keyTimes="0;.1;.2;1" dur="2.6s" repeatCount="indefinite"/>'
             f'{text(w - 26, 30, "↗", 16, "{c}", SANS, 900, "middle")}</g>')
    if VARIANT == "slab":
        body = (f'<rect x="5" y="5" width="{w - 5}" height="{h - 5}" fill="{RED}"/>'
                f'<rect x="1.25" y="1.25" width="{w - 7.5}" height="{h - 7.5}" fill="{BG}" stroke="{FG}" stroke-width="2.5"/>'
                + text(16, 27, escape(name), 14, FG, MONO, 700, spacing=1.2) + arrow.replace("{c}", FG))
    elif VARIANT == "ticket":
        px = w - 44
        body = (ticket_shape(0, 0, w, h, [(px, 0), (px, h)], 2.2)
                + f'<line x1="{px}" y1="10" x2="{px}" y2="{h - 10}" stroke="{FG}" stroke-width="2" stroke-dasharray="3 4"/>'
                + text(16, 29, escape(name), 14, FG, MONO, 700, spacing=1.2) + arrow.replace("{c}", RED).replace(f'x="{w - 26}"', f'x="{w - 22}"'))
    else:
        body = (f'<rect width="{w}" height="{h}" fill="{BG}"/>' + text(10, 26, escape(name), 15, FG, SANS, 900, spacing=0.5)
                + f'<rect x="10" y="34" width="0" height="5" fill="{RED}">'
                + ease("animate", "width", 0, w - 20, 0.3, 0.6) + "</rect>" + arrow.replace("{c}", FG))
    return svg(w, h, name, [body])


# ---------------------------------------------------------------- main
SECTIONS = [("projects", "Projects", "02"), ("competitive", "Competitive Programming", "03"),
            ("experience", "Experience", "04"), ("activity", "Activity", "05"), ("contact", "Contact", "06")]
BUTTONS = ["EMAIL", "LINKEDIN", "GITHUB", "LEETCODE", "CODEFORCES"]



# ---------------------------------------------------------------- stack + project tickets (ticket style in every variant)
def chip(x, y, s, t, solid=True, size=11.5, h=24):
    w = len(s) * (size * 0.6 + 0.4) + 22
    fill, ink = (FG, "#fff") if solid else (BG, FG)
    return w, wipe(f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{h}" fill="{fill}" stroke="{FG}" stroke-width="1.5"/>'
                   + text(x + 11, y + h / 2 + size * 0.36, escape(s.upper()), size, ink, MONO, 700, spacing=0.4), t, 0.18)


def build_stack(groups):
    W, stub, pad = 860, 150, 24
    x0, xmax = stub + pad, W - pad
    rows, y, t = [], 30, 0.5
    for gi, (name, items) in enumerate(groups):
        rows.append(label(x0, y + 4, name, MUTED))
        y += 14
        x = x0
        for k, it in enumerate(items):
            w = len(it) * 7.3 + 22
            if x + w > xmax:
                x, y = x0, y + 32
            w, g = chip(x, y, it, t, solid=not (gi == len(groups) - 1 and it == items[-1]))
            rows.append(g)
            x += w + 8
            t += 0.05
        y += 32 + 16
    H = y + 6
    b = [ticket_shape(0, 0, W, H, [(stub, 0), (stub, H)])]
    b.append(f'<line x1="{stub}" y1="14" x2="{stub}" y2="{H - 14}" stroke="{FG}" stroke-width="1.5" stroke-dasharray="2 5"/>')
    b.append(text(22, 40, "No. 01", 13, RED, MONO, 700))
    b.append(decrypt(22, 78, "STACK", 0.1, 28, FG, 900)[0])
    b.append(label(22, 100, f"{sum(len(i) for _, i in groups)} tools"))
    b.append(barcode(22, H - 58, stub - 44, 36, "stack", 0.4))
    b += rows
    return svg(W, H, "Tech stack: " + ", ".join(i for _, its in groups for i in its), b)


def wrap(s, width):
    out, line = [], ""
    for w in s.split():
        if len(line) + len(w) + 1 > width:
            out.append(line); line = w
        else:
            line = (line + " " + w).strip()
    return out + [line]


def build_project(i, name, desc, tags):
    W, H, stub = 420, 176, 74
    b = [ticket_shape(0, 0, W, H, [(stub, 0), (stub, H)])]
    b.append(f'<line x1="{stub}" y1="14" x2="{stub}" y2="{H - 14}" stroke="{FG}" stroke-width="1.5" stroke-dasharray="2 5"/>')
    b.append(text(stub / 2, 34, f"{i:02d}", 26, FG, SANS, 900, "middle"))
    b.append(text(stub / 2, 50, "No.", 9.5, RED, MONO, 700, "middle", 1))
    b.append(barcode(16, H - 64, stub - 32, 44, name, 0.5))
    x = stub + 20
    b.append(decrypt(x, 44, name.upper(), 0.15, 21, FG, 900)[0])
    b.append(f'<g><animateTransform attributeName="transform" type="translate" values="0 0;3 -3;0 0" keyTimes="0;.5;1" '
             f'dur="1.6s" begin="2s" repeatCount="indefinite"/>' + text(W - 22, 40, "\u2197", 20, RED, SANS, 900, "end") + "</g>")
    for k, ln in enumerate(wrap(desc, 44)[:3]):
        b.append(wipe(text(x, 74 + k * 17, escape(ln), 11.5, MUTED, MONO), 0.6 + k * 0.12))
    cx = x
    for k, tg in enumerate(tags):
        w, g = chip(cx, H - 40, tg, 1.1 + k * 0.08, solid=k == 0, size=10, h=21)
        b.append(g)
        cx += w + 6
    return svg(W, H, f"{name}: {desc}", b)


def main():
    global VARIANT
    args = sys.argv[1:]
    with open(os.path.join(ROOT, "profile.json"), encoding="utf-8") as fh:
        p = json.load(fh)
    gh = fetch_github(p["github"])
    cache = os.path.join(ROOT, "assets", "github-stats.json")
    if gh["repos"] is None and os.path.exists(cache):  # rate-limited: reuse the last good numbers
        with open(cache, encoding="utf-8") as fh:
            gh = {**gh, **{k: v for k, v in json.load(fh).items() if v is not None}}
    elif gh["repos"] is not None:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with open(cache, "w", encoding="utf-8") as fh:
            json.dump(gh, fh)
    lc = fetch_leetcode(p["leetcode"])
    cf = fetch_codeforces(p["codeforces"])

    gl = [f"{gh['repos']} repos" if gh["repos"] is not None else None,
          f"{gh['stars']} star{'' if gh['stars'] == 1 else 's'}" if gh["stars"] is not None else None,
          f"{gh['contributions']:,} contributions/yr" if gh["contributions"] is not None else None]
    tokens = {"now": p["now"], "github_line": " · ".join(x for x in gl if x) or "—"}
    if lc:
        tokens.update(lc_solved=lc["solved"].get("All", 0), lc_max_streak=lc["max_streak"])
    if cf:
        tokens.update(cf_rating=cf["rating"] or "unrated", cf_rank=cf["rank"], cf_solved=cf["solved"])

    variants = VARIANTS if "--all-variants" in args else [args[args.index("--variant") + 1] if "--variant" in args else p.get("variant", "slab")]
    for v in variants:
        VARIANT = v
        rng.seed(7)
        outdir = os.path.join(ROOT, "assets", v) if "--all-variants" in args else os.path.join(ROOT, "assets")
        os.makedirs(outdir, exist_ok=True)
        out = {"intro.svg": build_intro(p, tokens), "experience.svg": build_experience(p["experience"]),
               "footer.svg": build_footer(p["outro"])}
        if lc:
            out["leetcode.svg"] = build_leetcode(lc)
            out["lc-rating.svg"] = build_lc_rating(lc)
        if cf:
            out["codeforces.svg"] = build_codeforces(cf)
            out["cf-rating.svg"] = build_cf_rating(cf)
        out["stack.svg"] = build_stack(p["stack"])
        for i, (nm, _repo, desc, tags) in enumerate(p["projects"], 1):
            out[f"proj-{i:02d}.svg"] = build_project(i, nm, desc, tags)
        for key, title, idx in SECTIONS:
            out[f"h-{key}.svg"] = heading(title, idx)
        for name in BUTTONS:
            out[f"btn-{name.lower()}.svg"] = build_button(name)
        for name, body in out.items():
            with open(os.path.join(outdir, name), "w", encoding="utf-8") as fh:
                fh.write(body)
        print(f"{v}: wrote {len(out)} files to {os.path.relpath(outdir, ROOT)}")
    if not lc:
        print("LeetCode unreachable: kept the previous leetcode.svg", file=sys.stderr)
    if not cf:
        print("Codeforces unreachable: kept the previous codeforces.svg and rating.svg", file=sys.stderr)


if __name__ == "__main__":
    main()
