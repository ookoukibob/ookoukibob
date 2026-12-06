#!/usr/bin/env python3
"""Build the decorative GitHub profile cards, including the contribution heatmap."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
import json, os
from pathlib import Path
from urllib.request import Request, urlopen

USER = "ookoukibob"
ROOT = Path(__file__).resolve().parents[1]
BG, FG, MUTED = "#1a1b27", "#c0caf5", "#787fa6"
PURPLE, PINK, BLUE, ORANGE = "#bb9af7", "#f2a7c5", "#7aa2f7", "#ff9e64"


def api():
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=365)
    q = '''
    query {
      user(login: "ookoukibob") {
        repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER) {
          totalCount nodes { stargazerCount forkCount languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } }
        }
        contributionsCollection(from: "%s", to: "%s") {
          totalCommitContributions totalPullRequestContributions totalIssueContributions
          contributionCalendar { totalContributions weeks { contributionDays { contributionCount date } } }
        }
      }
      search(query: "is:pr is:open author:ookoukibob", type: ISSUE, first: 1) { issueCount }
    }
    ''' % (start.isoformat(), end.isoformat())
    req = Request("https://api.github.com/graphql", data=json.dumps({"query": q}).encode(),
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                 "Content-Type": "application/json", "User-Agent": "ookoukibob-profile"})
    with urlopen(req, timeout=30) as res:
        result = json.loads(res.read())
    if result.get("errors"):
        raise RuntimeError(result["errors"])
    return result["data"]


def t(x, y, s, size=11, color=FG, weight=400, anchor="start"):
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" text-anchor="{anchor}" font-family="Segoe UI,Arial,sans-serif" font-weight="{weight}">{escape(str(s))}</text>'


def bow(x, y):
    return f'<g transform="translate({x} {y})" fill="{PINK}"><path d="M0 0 C-20 -17 -31 -8 -22 5 C-13 13 -5 6 0 0Z"/><path d="M0 0 C20 -17 31 -8 22 5 C13 13 5 6 0 0Z"/><circle r="4" fill="#ffe0ed"/></g>'


def card(w, h, title, subtitle=""):
    a = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
         f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="15" fill="{BG}" stroke="{PURPLE}" stroke-width="1.5"/>',
         f'<rect x="7" y="7" width="{w-14}" height="{h-14}" rx="11" fill="none" stroke="{PINK}" stroke-opacity=".5" stroke-dasharray="1 5"/>',
         t(25, 35, title, 17, PURPLE, 650), bow(w-38, 27)]
    if subtitle:
        a.append(t(26, 53, subtitle, 9, MUTED))
    for x in range(20, w-10, 14):
        a.extend([f'<circle cx="{x}" cy="9" r="1" fill="{PINK}"/>', f'<circle cx="{x}" cy="{h-9}" r="1" fill="{PINK}"/>'])
    return a


def generate(d):
    u, r = d["user"], d["user"]["repositories"]
    c, cal = u["contributionsCollection"], u["contributionsCollection"]["contributionCalendar"]
    commits, prs, issues = c["totalCommitContributions"], c["totalPullRequestContributions"], c["totalIssueContributions"]
    total = cal["totalContributions"]
    stars = sum(x["stargazerCount"] for x in r["nodes"])
    forks = sum(x["forkCount"] for x in r["nodes"])

    a = card(720, 205, "a little github corner", "public repositories · rolling 365 days")
    items = [("REPOSITORIES", r["totalCount"], BLUE), ("STARS", stars, PINK),
             ("FORKS", forks, ORANGE), ("OPEN PRs", d["search"]["issueCount"], PURPLE)]
    for i, (label, value, color) in enumerate(items):
        x, y = 30 + (i % 2) * 170, 100 + (i // 2) * 57
        a += [t(x, y, label, 9, MUTED, 600), t(x, y+27, f"{value:,}", 23, color, 650)]
    a.append(f'<path d="M385 68 V181" stroke="{PURPLE}" opacity=".25"/>')
    cx, cy, radius, sw = 520, 128, 43, 14
    circ = 2 * 3.141592653589793 * radius
    offset = 0
    for value, color in [(commits, PURPLE), (prs, BLUE), (issues, ORANGE)]:
        length = circ * value / max(total, 1)
        a.append(f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-dasharray="{length:.2f} {circ-length:.2f}" stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 {cx} {cy})"/>')
        offset += length
    a += [t(cx, cy-1, f"{total:,}", 19, FG, 650, "middle"), t(cx, cy+14, "contribs", 8, MUTED, 500, "middle")]
    for i, (name, value, color) in enumerate([("commits", commits, PURPLE), ("pull requests", prs, BLUE), ("issues", issues, ORANGE)]):
        y = 98 + i*26
        a += [f'<circle cx="610" cy="{y-3}" r="4" fill="{color}"/>', t(622, y, f"{name}  {value:,}", 9)]
    a.append("</svg>")

    h = card(720, 154, "365 days in squares", "contribution activity")
    for i, name in enumerate(["Mon", "", "Wed", "", "Fri", "", ""]):
        if name: h.append(t(27, 78+i*10, name, 8, MUTED))
    shades = ["#292e42", "#51466f", "#765c9f", "#a47bd2", "#e5b4d0"]
    weeks = cal["weeks"]
    for col, week in enumerate(weeks[-53:]):
        for day in week["contributionDays"]:
            dt = datetime.strptime(day["date"], "%Y-%m-%d")
            level = day["contributionCount"]
            level = 0 if level == 0 else 1 if level <= 2 else 2 if level <= 5 else 3 if level <= 9 else 4
            h.append(f'<rect x="{77+col*11}" y="{66+dt.weekday()*11}" width="8" height="8" rx="2" fill="{shades[level]}"/>')
    seen = set()
    for col, week in enumerate(weeks[-53:]):
        if week["contributionDays"]:
            dt = datetime.strptime(week["contributionDays"][0]["date"], "%Y-%m-%d")
            key = (dt.year, dt.month)
            if key not in seen:
                seen.add(key)
                h.append(t(77+col*11, 61, dt.strftime("%b"), 8, MUTED))
    h += [t(77, 145, f"{total:,} contributions", 9, PINK, 600), "</svg>"]

    langs = Counter()
    for repo in r["nodes"]:
        for edge in repo["languages"]["edges"]:
            langs[edge["node"]["name"]] += edge["size"]
    entries, byte_total = langs.most_common(7), sum(langs.values()) or 1
    l = card(720, 224, "languages i keep coming back to", "owned public repositories · language bytes")
    palette = [PURPLE, BLUE, PINK, ORANGE, "#9ece6a", "#7dcfff", "#f7768e"]
    for i, (name, amount) in enumerate(entries):
        y, pct = 78+i*19, amount/byte_total*100
        l += [t(30, y+8, name, 10, FG, 550),
              f'<rect x="155" y="{y-1}" width="505" height="9" rx="4.5" fill="#24283b"/>',
              f'<rect x="155" y="{y-1}" width="{max(2,505*pct/100):.2f}" height="9" rx="4.5" fill="{palette[i]}"/>',
              t(674, y+8, f"{pct:.1f}%", 9, FG, 500, "end")]
    l.append("</svg>")

    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    for name, content in [("github-stats.svg", a), ("contribution-heatmap.svg", h), ("top-languages.svg", l)]:
        (out/name).write_text("\n".join(content)+"\n", encoding="utf-8")


if __name__ == "__main__":
    generate(api())
