#!/usr/bin/env python3
"""Generate compact GitHub profile statistics and language cards."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
import json, os
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BG, PANEL, FG, MUTED = "#1a1b27", "#24283b", "#c0caf5", "#787fa6"
PURPLE, PINK, BLUE, ORANGE, GREEN = "#bb9af7", "#f2a7c5", "#7aa2f7", "#ff9e64", "#9ece6a"


def fetch():
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=365)
    query = '''
    query {
      user(login: "ookoukibob") {
        repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER) {
          totalCount
          nodes { stargazerCount forkCount languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } }
        }
        contributionsCollection(from: "%s", to: "%s") {
          totalCommitContributions totalPullRequestContributions totalIssueContributions
          contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
        }
      }
      search(query: "is:pr is:open author:ookoukibob", type: ISSUE, first: 1) { issueCount }
    }
    ''' % (start.isoformat(), end.isoformat())
    req = Request("https://api.github.com/graphql", data=json.dumps({"query": query}).encode(),
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                 "Content-Type": "application/json", "User-Agent": "ookoukibob-profile"})
    with urlopen(req, timeout=30) as response:
        result = json.loads(response.read())
    if result.get("errors"):
        raise RuntimeError(result["errors"])
    return result["data"]


def label(x, y, value, size=11, color=FG, weight=400, anchor="start"):
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" text-anchor="{anchor}" font-family="Segoe UI,Arial,sans-serif" font-weight="{weight}">{escape(str(value))}</text>'


def sparkle(x, y, scale=1):
    return (f'<g transform="translate({x} {y}) scale({scale})" fill="{PINK}" opacity=".9">'
            '<path d="M0 -7 C1 -2 2 -1 7 0 C2 1 1 2 0 7 C-1 2 -2 1 -7 0 C-2 -1 -1 -2 0 -7Z"/>'
            '</g>')


def frame(width, height, title):
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect x="1" y="1" width="{width-2}" height="{height-2}" rx="14" fill="{BG}" stroke="{PURPLE}" stroke-width="1.3"/>',
        f'<rect x="7" y="7" width="{width-14}" height="{height-14}" rx="10" fill="none" stroke="{PINK}" stroke-opacity=".4" stroke-dasharray="1 5"/>',
        label(25, 34, title, 16, PURPLE, 650),
        sparkle(width-34, 26, .9),
    ]
    for x in range(20, width-10, 15):
        parts.extend([f'<circle cx="{x}" cy="9" r=".9" fill="{PINK}" opacity=".7"/>',
                      f'<circle cx="{x}" cy="{height-9}" r=".9" fill="{PINK}" opacity=".7"/>'])
    return parts


def generate(data):
    user = data["user"]
    repos = user["repositories"]
    nodes = repos["nodes"]
    contribution = user["contributionsCollection"]
    total_contribs = contribution["contributionCalendar"]["totalContributions"]
    stats = [
        ("REPOS", repos["totalCount"], BLUE),
        ("STARS", sum(repo["stargazerCount"] for repo in nodes), PINK),
        ("FORKS", sum(repo["forkCount"] for repo in nodes), ORANGE),
        ("CONTRIBUTIONS", total_contribs, PURPLE),
        ("OPEN PRs", data["search"]["issueCount"], GREEN),
    ]

    overview = frame(720, 116, "Overview")
    for index, (name, value, color) in enumerate(stats):
        x = 28 + index * 137
        overview.append(label(x, 65, name, 9, MUTED, 650))
        overview.append(label(x, 94, f"{value:,}", 23, color, 650))
        if index < len(stats)-1:
            overview.append(f'<path d="M{x+116} 53 V98" stroke="{PURPLE}" opacity=".16"/>')
    overview.append("</svg>")

    days = [
        day
        for week in contribution["contributionCalendar"]["weeks"]
        for day in week["contributionDays"]
    ]
    days.sort(key=lambda day: day["date"])
    running_total = 0
    cumulative = []
    for day in days:
        running_total += day["contributionCount"]
        cumulative.append((day["date"], running_total))

    activity = frame(720, 220, "Activity")
    left, right, top, bottom = 48, 672, 66, 170
    max_value = max(running_total, 1)
    points = []
    for i, (date, value) in enumerate(cumulative):
        x = left + (right-left) * i / max(1, len(cumulative)-1)
        y = bottom - (bottom-top) * value / max_value
        points.append((x, y))

    for tick in range(4):
        value = max_value * tick / 3
        y = bottom - (bottom-top) * tick / 3
        activity.append(f'<path d="M{left} {y:.1f} H{right}" stroke="{PURPLE}" opacity=".13" stroke-dasharray="2 5"/>')
        activity.append(label(40, y+3, f"{int(value):,}", 8, MUTED, 400, "end"))

    if points:
        line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        area = f"{left},{bottom} " + line + f" {right},{bottom}"
        activity.append(f'<polygon points="{area}" fill="{PURPLE}" opacity=".10"/>')
        activity.append(f'<polyline points="{line}" fill="none" stroke="{PINK}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>')

        previous_month = None
        for i, (date, value) in enumerate(cumulative):
            month = date[:7]
            if month != previous_month:
                x, y = points[i]
                activity.append(f'<path d="M{x:.1f} {bottom} V{bottom+4}" stroke="{MUTED}" opacity=".7"/>')
                activity.append(label(x, 194, datetime.strptime(month, "%Y-%m").strftime("%b"), 9, MUTED, 500, "middle"))
                previous_month = month

        last_x, last_y = points[-1]
        activity.append(f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="4" fill="{PINK}" stroke="{BG}" stroke-width="2"/>')
        activity.append(label(670, 55, f"{running_total:,}", 10, PINK, 650, "end"))
    activity.append("</svg>")

    language_bytes = Counter()
    for repo in nodes:
        for edge in repo["languages"]["edges"]:
            language_bytes[edge["node"]["name"]] += edge["size"]
    entries = language_bytes.most_common(7)
    total_bytes = sum(language_bytes.values()) or 1
    palette = [PURPLE, BLUE, PINK, ORANGE, GREEN, "#7dcfff", "#f7768e"]
    languages = frame(720, 205, "Languages")
    for index, (name, amount) in enumerate(entries):
        y = 67 + index * 18
        percent = amount / total_bytes * 100
        languages.extend([
            label(28, y+8, name, 10, FG, 550),
            f'<rect x="150" y="{y-1}" width="500" height="9" rx="4.5" fill="{PANEL}"/>',
            f'<rect x="150" y="{y-1}" width="{max(2, 500*percent/100):.2f}" height="9" rx="4.5" fill="{palette[index]}"/>',
            label(680, y+8, f"{percent:.1f}%", 9, FG, 500, "end"),
        ])
    languages.append("</svg>")

    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "github-stats.svg").write_text("\n".join(overview) + "\n", encoding="utf-8")
    (assets / "top-languages.svg").write_text("\n".join(languages) + "\n", encoding="utf-8")
    (assets / "activity.svg").write_text("\n".join(activity) + "\n", encoding="utf-8")


if __name__ == "__main__":
    generate(fetch())
