#!/usr/bin/env python3
"""Generate self-hosted GitHub profile cards using GitHub's GraphQL API."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

USERNAME = "ookoukibob"
ROOT = Path(__file__).resolve().parents[1]
BG = "#1a1b27"
FG = "#a9b1d6"
PURPLE = "#bb9af7"
BLUE = "#7aa2f7"
ORANGE = "#ff9e64"
MUTED = "#565f89"


def query_github():
    token = os.environ["GITHUB_TOKEN"]
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=365)
    query = """
    query {
      user(login: "%s") {
        repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER) {
          totalCount
          nodes {
            stargazerCount
            forkCount
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges { size node { name } }
            }
          }
        }
        contributionsCollection(from: "%s", to: "%s") {
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
          totalRepositoryContributions
        }
      }
      search(query: "is:pr is:open author:%s", type: ISSUE, first: 1) {
        issueCount
      }
    }
    """ % (USERNAME, start.isoformat(), end.isoformat(), USERNAME)
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "ookoukibob-profile-stats",
        },
    )
    with urlopen(request, timeout=30) as response:
        payload = json.loads(response.read())
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]


def svg_text(x, y, value, size=13, color=FG, weight=400):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
        f'font-family="Segoe UI,Arial,sans-serif" font-weight="{weight}">'
        f'{escape(str(value))}</text>'
    )


def card_start(width, height, title):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" rx="10" fill="{BG}"/>',
        svg_text(22, 30, title, 16, PURPLE, 600),
    ]


def write_cards(data):
    repos = data["user"]["repositories"]
    nodes = repos["nodes"]
    contributions = data["user"]["contributionsCollection"]
    stars = sum(repo["stargazerCount"] for repo in nodes)
    forks = sum(repo["forkCount"] for repo in nodes)
    commits = contributions["totalCommitContributions"]
    prs = contributions["totalPullRequestContributions"]
    issues = contributions["totalIssueContributions"]
    total = commits + prs + issues
    open_prs = data["search"]["issueCount"]

    stats = card_start(495, 174, "GitHub Stats")
    metrics = [
        ("Public repositories", repos["totalCount"], BLUE),
        ("Stars earned", stars, PURPLE),
        ("Forks", forks, ORANGE),
        ("Contributions · 365 days", total, BLUE),
        ("Commits", commits, PURPLE),
        ("Pull requests", prs, ORANGE),
        ("Issues", issues, BLUE),
        ("Open PRs", open_prs, PURPLE),
    ]
    positions = [(22, 65), (265, 65), (22, 105), (265, 105),
                 (22, 145), (145, 145), (265, 145), (390, 145)]
    for (label, value, color), (x, y) in zip(metrics, positions):
        stats.append(svg_text(x, y - 13, label, 10, FG))
        stats.append(svg_text(x, y + 5, f"{value:,}", 19, color, 600))
    stats.append(svg_text(22, 166, "Public repositories · rolling 365-day contribution window", 8, MUTED))
    stats.append("</svg>")

    language_totals = Counter()
    for repo in nodes:
        for edge in repo["languages"]["edges"]:
            language_totals[edge["node"]["name"]] += edge["size"]
    languages = language_totals.most_common(6)
    total_bytes = sum(language_totals.values()) or 1

    langs = card_start(495, 174, "Top Languages")
    if languages:
        y = 57
        bar_x, bar_width = 22, 451
        palette = [PURPLE, BLUE, ORANGE, "#9ece6a", "#7dcfff", "#f7768e"]
        offset = 0
        for index, (name, amount) in enumerate(languages):
            percentage = amount / total_bytes * 100
            langs.append(svg_text(22, y, name, 11, FG, 500))
            langs.append(svg_text(473, y, f"{percentage:.1f}%", 10, FG, 400))
            langs.append(f'<rect x="{bar_x}" y="{y + 8}" width="{bar_width}" height="7" rx="3.5" fill="#292e42"/>')
            width = max(2, bar_width * percentage / 100)
            langs.append(f'<rect x="{bar_x}" y="{y + 8}" width="{width:.2f}" height="7" rx="3.5" fill="{palette[index % len(palette)]}"/>')
            y += 19
    else:
        langs.append(svg_text(22, 70, "No public language data available", 12))
    langs.append(svg_text(22, 164, "Based on language bytes in owned public repositories", 8, MUTED))
    langs.append("</svg>")

    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "github-stats.svg").write_text("\n".join(stats) + "\n", encoding="utf-8")
    (assets / "top-languages.svg").write_text("\n".join(langs) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_cards(query_github())
