#!/usr/bin/env python3
"""Build the Star-atlas README cards from profile.json plus live LeetCode / Codeforces data.

    python scripts/build_cards.py      # -> assets/*.svg

Every SVG animates with SMIL only, so it plays inside a GitHub README <img>.
If a data source cannot be reached, the card that depends on it is left as it was.
"""
import datetime as dt
import json
import os
import random
import sys
import urllib.request
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BG, FG, MUT, ACC, LINE, BAR = "#080c1c", "#e8ecff", "#8590b8", "#9fb8ff", "#1c2442", "#36457a"
SERIF = "Georgia,'Times New Roman',serif"
SANS = "'Segoe UI',-apple-system,Helvetica,Arial,sans-serif"
W = 860


def e(s):
    return escape(str(s))


def svg(w, h, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{e(title)}"><title>{e(title)}</title>'
            f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="6" fill="{BG}" stroke="{LINE}"/>{body}</svg>')


def t(x, y, s, size=12.5, fill=FG, font=SANS, weight=400, anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}" {extra}>{e(s)}</text>')


def fade(delay, dur=0.5):
    return (f'opacity="0"><animate attributeName="opacity" from="0" to="1" begin="{delay}s" dur="{dur}s" fill="freeze"/')


def label(x, y, s, w):
    """Small caps section label with an outlined star marker and a rule."""
    tw = len(s) * 9.2 + 6
    return (f'<circle cx="{x+4}" cy="{y-4}" r="3.6" fill="none" stroke="{ACC}"/>'
            + t(x + 16, y, s.upper(), 10.5, MUT, extra='letter-spacing="2.6"')
            + f'<line x1="{x+16+tw}" x2="{w-16}" y1="{y-4}" y2="{y-4}" stroke="{LINE}"/>')


def weeks(calendar, n=52):
    today = dt.datetime.now(dt.timezone.utc).date()
    out = [0] * n
    for d, v in (calendar or {}).items():
        k = (today - d).days // 7
        if 0 <= k < n:
            out[n - 1 - k] += v
    return out


def bars(x, y, w, h, vals, delay=0.6):
    m = max(vals) or 1
    bw = w / len(vals)
    out = []
    for i, v in enumerate(vals):
        bh = max(1.2 if v else 0.6, v / m * h)
        col = ACC if v >= m * 0.7 else BAR
        out.append(f'<rect x="{x+i*bw+0.6:.1f}" y="{y+h-bh:.1f}" width="{bw-1.2:.1f}" height="{bh:.1f}" fill="{col}" '
                   f'transform-origin="0 {y+h}"><animate attributeName="height" from="0" to="{bh:.1f}" begin="{delay+i*0.012:.2f}s" '
                   f'dur=".6s" fill="freeze"/><animate attributeName="y" from="{y+h}" to="{y+h-bh:.1f}" begin="{delay+i*0.012:.2f}s" '
                   f'dur=".6s" fill="freeze"/></rect>')
    return "".join(out)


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




# ---------------------------------------------------------------- cards
def build_intro(p):
    H = 172
    rnd = random.Random(7)
    ox = 520  # sky panel origin
    sky = [f'<line x1="{ox}" x2="{W-1}" y1="{y}" y2="{y}" stroke="{LINE}"/>' for y in (30, 75, 120, 165)]
    sky += [f'<line x1="{x}" x2="{x}" y1="1" y2="{H-1}" stroke="{LINE}"/>' for x in range(ox + 20, W, 60)]
    for i in range(46):
        x, y = ox + rnd.uniform(4, W - ox - 8), rnd.uniform(6, H - 6)
        r = 1.2 if i % 5 == 0 else 0.7
        sky.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="#c7d3ff"><animate attributeName="opacity" '
                   f'values="1;.2;1" dur="{2+i%4}s" begin="{(i%7)*.3:.1f}s" repeatCount="indefinite"/></circle>')
    pts = [(560, 40), (610, 30), (670, 62), (720, 36), (775, 72), (815, 42), (765, 124), (690, 134), (628, 112)]
    poly = " ".join(f"{x},{y}" for x, y in pts)
    sky.append(f'<polyline points="{poly}" fill="none" stroke="{ACC}" stroke-width="1" pathLength="1" '
               f'stroke-dasharray="1" stroke-dashoffset="1"><animate attributeName="stroke-dashoffset" from="1" to="0" '
               f'begin=".4s" dur="2.5s" fill="freeze"/></polyline>')
    for i, ((x, y), pr) in enumerate(zip(pts, p["projects"])):
        sky.append(f'<circle cx="{x}" cy="{y}" r="2.6" fill="{FG}" {fade(.4+i*.27, .2)}></circle>')
        sky.append(f'<text x="{x-5 if x > 760 else x+5}" y="{y-5}" text-anchor="{'end' if x > 760 else 'start'}" font-family="{SERIF}" font-size="8.5" fill="{MUT}" opacity="0">{e(pr[0])}'
                   f'<animate attributeName="opacity" from="0" to="1" begin="{.5+i*.27:.2f}s" dur=".3s" fill="freeze"/></text>')
    first, last = p["name"][:6], p["name"][6:]
    name = (f'<text x="22" y="60" font-family="{SERIF}" font-size="40" letter-spacing="8" fill="{FG}">{e(first.upper())}'
            f'<tspan fill="{ACC}">{e(last.upper())}</tspan></text>')
    rows = [("Education", p["facts"][0]["value"]), ("Focus", p["facts"][1]["value"]), ("Now", p["now"])]
    facts = "".join(t(22, 112 + i * 20, k.upper(), 10.5, ACC, extra='letter-spacing="1.8"') + t(118, 112 + i * 20, v, 13)
                    for i, (k, v) in enumerate(rows[:2]))
    facts += t(22, 152, "NOW", 10.5, ACC, extra='letter-spacing="1.8"')
    facts += (f'<text x="118" y="152" font-family="{SANS}" font-size="13" fill="{FG}">{e(p["now"])}'
              f'<tspan dx="3" fill="{ACC}">\u258c<animate attributeName="fill-opacity" values="1;0;1" dur="1s" '
              f'calcMode="discrete" repeatCount="indefinite"/></tspan></text>')
    cur = ''
    body = (f'<clipPath id="c"><rect x="1" y="1" width="{W-2}" height="{H-2}" rx="6"/></clipPath><g clip-path="url(#c)">'
            + "".join(sky) + '</g>' + name + t(22, 84, p["role"], 12, MUT) + facts + cur)
    return svg(W, H, f'{p["name"]}: {p["role"]}', body)


def build_stack(groups):
    rows, y = [], 52
    for g, items in groups:
        rows.append(t(22, y, g, 12.5, ACC, weight=600))
        rows.append(t(118, y, "  ·  ".join(items), 12.5))
        y += 22
    H = y - 4
    return svg(W, H, "Tech stack", label(22, 26, "Stack", W) + "".join(rows))


def build_heading(title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="26" viewBox="0 0 {W} 26" role="img" '
            f'aria-label="{e(title)}">{label(4, 18, title, W + 12)}</svg>')


def build_project(i, name, desc):
    H = 34
    d = desc if len(desc) <= 92 else desc[:89].rstrip() + "…"
    body = (t(18, 22, f"{i:02d}", 12, ACC, extra='font-variant-numeric="tabular-nums"') + t(52, 22, name, 13, weight=700)
            + t(200, 22, d, 12.5, MUT) + t(W - 18, 22, "↗", 12, ACC, anchor="end"))
    return svg(W, H, f"{name}: {desc}", body)


def stat(title, big, right, sub, row, vals):
    w, H = 425, 150
    body = (label(16, 24, title, w) + t(16, 46, right, 11.5, MUT)
            + f'<text x="{w-16}" y="46" font-family="{SANS}" font-size="11.5" fill="{MUT}" text-anchor="end">{sub}</text>'
            + f'<text x="16" y="84" font-family="{SERIF}" font-size="36" fill="{FG}">{e(big)}'
              f'<tspan font-family="{SANS}" font-size="12" fill="{MUT}"> solved</tspan></text>'
            + f'<text x="16" y="104" font-family="{SANS}" font-size="11.5" fill="{MUT}">{row}</text>'
            + bars(16, 112, w - 32, 28, vals))
    return svg(w, H, title, body)


def hi(v):
    return f'<tspan fill="{FG}">{e(v)}</tspan>'


def build_leetcode(lc):
    s = lc["solved"]
    sub = f'streak <tspan fill="{ACC}">{lc["streak"]}d</tspan> · max {lc["max_streak"]}d'
    row = f'Easy {hi(s.get("Easy",0))}   Medium {hi(s.get("Medium",0))}   Hard {hi(s.get("Hard",0))}'
    rank = f'rank #{lc["ranking"]:,}' if lc.get("ranking") else ""
    return stat("LeetCode", s.get("All", 0), rank, sub, row, weeks(lc["calendar"]))


def build_codeforces(cf):
    sub = f'streak <tspan fill="{ACC}">{cf["streak"]}d</tspan> · max {cf["max_streak"]}d'
    row = f'rating {hi(cf["rating"] or "unrated")}   {e(cf["rank"])}   max {hi(cf["max_rating"] or "—")}'
    return stat("Codeforces", cf["solved"], f'{cf["rank"]} · {cf["rating"] or "unrated"}', sub, row, weeks(cf["calendar"]))


def build_experience(items):
    H = 44 + 24 * len(items)
    rows = []
    for i, it in enumerate(items):
        y = 56 + i * 24
        rows.append(t(22, y, it["role"], 13, weight=700) + t(330, y, it["company"], 13, ACC if i == 0 else FG)
                    + t(560, y, it["dates"], 12.5, MUT) + t(W - 22, y, it["location"], 12.5, MUT, anchor="end"))
    return svg(W, H, "Experience", label(22, 26, "Experience", W) + "".join(rows))


def build_button(name):
    w, H = 150, 36
    body = (f'<circle cx="20" cy="18" r="3.6" fill="none" stroke="{ACC}"/>' + t(34, 22.5, name, 12.5, FG)
            + t(w - 14, 22.5, "↗", 12, ACC, anchor="end"))
    return svg(w, H, name, body)


BUTTONS = ("Email", "LinkedIn", "GitHub", "LeetCode", "Codeforces")
HEADINGS = ("Projects", "Competitive programming", "Activity", "Contact")


def main():
    with open(os.path.join(ROOT, "profile.json"), encoding="utf-8") as fh:
        p = json.load(fh)
    lc = fetch_leetcode(p["leetcode"])
    cf = fetch_codeforces(p["codeforces"])
    outdir = os.path.join(ROOT, "assets")
    os.makedirs(outdir, exist_ok=True)
    out = {"intro.svg": build_intro(p), "stack.svg": build_stack(p["stack"]),
           "experience.svg": build_experience(p["experience"])}
    if lc:
        out["leetcode.svg"] = build_leetcode(lc)
    if cf:
        out["codeforces.svg"] = build_codeforces(cf)
    for i, (nm, _repo, desc, _tags) in enumerate(p["projects"], 1):
        out[f"proj-{i:02d}.svg"] = build_project(i, nm, desc)
    for h in HEADINGS:
        out[f"h-{h.split()[0].lower()}.svg"] = build_heading(h)
    for b in BUTTONS:
        out[f"btn-{b.lower()}.svg"] = build_button(b)
    for name, body in out.items():
        with open(os.path.join(outdir, name), "w", encoding="utf-8") as fh:
            fh.write(body)
    print(f"wrote {len(out)} files to assets/")
    if not lc:
        print("LeetCode unreachable: kept the previous leetcode.svg", file=sys.stderr)
    if not cf:
        print("Codeforces unreachable: kept the previous codeforces.svg", file=sys.stderr)


if __name__ == "__main__":
    main()
