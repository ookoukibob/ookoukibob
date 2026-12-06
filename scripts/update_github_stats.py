#!/usr/bin/env python3
"""Generate compact GitHub profile statistics and language cards."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
import json, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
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
          nodes { name defaultBranchRef { name } stargazerCount forkCount languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } }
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


CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".html", ".css",
    ".scss", ".sass", ".less", ".c", ".h", ".cc", ".cpp", ".hpp", ".ino",
    ".rs", ".go", ".java", ".kt", ".kts", ".cs", ".fs", ".php", ".rb",
    ".swift", ".m", ".mm", ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd",
    ".sql", ".vue", ".svelte", ".dart", ".lua", ".r", ".jl", ".ex", ".exs",
}
IGNORED_DIRS = {
    ".git", "node_modules", "dist", "build", "coverage", "vendor",
    ".venv", "venv", "__pycache__", "target", ".next", ".nuxt",
}


def github_json(url):
    request = Request(url, headers={
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ookoukibob-profile",
    })
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def count_file_lines(url):
    try:
        request = Request(url, headers={"User-Agent": "ookoukibob-profile"})
        with urlopen(request, timeout=20) as response:
            content = response.read().decode("utf-8", errors="replace")
        return sum(1 for line in content.splitlines() if line.strip())
    except Exception:
        return 0


EXTENSION_LANGUAGE = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".html": "HTML", ".css": "CSS", ".scss": "CSS",
    ".sass": "CSS", ".less": "CSS", ".c": "C", ".h": "C", ".cc": "C++", ".cpp": "C++", ".hpp": "C++",
    ".ino": "C++", ".rs": "Rust", ".go": "Go", ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin",
    ".cs": "C#", ".fs": "F#", ".php": "PHP", ".rb": "Ruby", ".swift": "Swift", ".m": "Objective-C",
    ".mm": "Objective-C++", ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell", ".ps1": "PowerShell",
    ".bat": "Batch", ".cmd": "Batch", ".sql": "SQL", ".vue": "Vue", ".svelte": "Svelte", ".dart": "Dart",
    ".lua": "Lua", ".r": "R", ".jl": "Julia", ".ex": "Elixir", ".exs": "Elixir",
}


def repository_loc(repo):
    name = repo["name"]
    branch = (repo.get("defaultBranchRef") or {}).get("name")
    if not branch:
        return name, 0, Counter()

    tree_url = (
        f"https://api.github.com/repos/ookoukibob/{quote(name, safe='')}"
        f"/git/trees/{quote(branch, safe='')}?recursive=1"
    )
    try:
        tree = github_json(tree_url)
    except Exception:
        return name, 0, Counter()

    files = []
    for item in tree.get("tree", []):
        if item.get("type") != "blob":
            continue
        path = item["path"]
        suffix = Path(path).suffix.lower()
        parts = Path(path).parts
        if any(part in IGNORED_DIRS for part in parts[:-1]):
            continue
        if suffix not in CODE_EXTENSIONS or item.get("size", 0) > 500_000:
            continue
        if Path(path).name.endswith((".min.js", ".min.css")):
            continue
        files.append((path, EXTENSION_LANGUAGE[suffix]))

    raw_urls = [
        f"https://raw.githubusercontent.com/ookoukibob/{quote(name, safe='')}/"
        f"{quote(branch, safe='')}/{quote(path, safe='/')}"
        for path, _ in files
    ]
    with ThreadPoolExecutor(max_workers=12) as pool:
        line_counts = list(pool.map(count_file_lines, raw_urls))
    language_lines = Counter()
    for (_, language), lines in zip(files, line_counts):
        language_lines[language] += lines
    return name, sum(line_counts), language_lines


def repository_code_stats(repositories):
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(repository_loc, repositories))
    language_lines = Counter()
    for _, _, counts in results:
        language_lines.update(counts)
    repository_lines = sorted(
        ((name, lines) for name, lines, _ in results if lines > 0),
        key=lambda item: item[1],
        reverse=True,
    )
    return repository_lines, language_lines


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

    repository_stats, language_lines = repository_code_stats(nodes)
    chart_height = max(150, 76 + len(repository_stats) * 27)
    repo_chart = frame(720, chart_height, "Repository LOC")
    chart_left, chart_right = 205, 650
    max_lines = max((lines for _, lines in repository_stats), default=1)
    for index, (repo_name, lines) in enumerate(repository_stats):
        y = 60 + index * 27
        bar_width =  max(2, (chart_right-chart_left) * lines / max_lines)
        color = [PURPLE, BLUE, PINK, ORANGE, GREEN, "#7dcfff", "#f7768e"][index % 7]
        repo_label = repo_name if len(repo_name) <= 25 else repo_name[:22] + "..."
        repo_chart.append(label(25, y+10, repo_label, 10, FG, 550))
        repo_chart.append(f'<rect x="{chart_left}" y="{y}" width="{chart_right-chart_left}" height="11" rx="5.5" fill="{PANEL}"/>')
        repo_chart.append(f'<rect x="{chart_left}" y="{y}" width="{bar_width:.2f}" height="11" rx="5.5" fill="{color}"/>')
        repo_chart.append(label(680, y+10, f"{lines:,}", 9, FG, 500, "end"))
    if not repository_stats:
        repo_chart.append(label(360, 92, "No source files found", 11, MUTED, 500, "middle"))
    repo_chart.append("</svg>")

    entries = language_lines.most_common(7)
    max_lines = max((amount for _, amount in entries), default=1)
    palette = [PURPLE, BLUE, PINK, ORANGE, GREEN, "#7dcfff", "#f7768e"]
    languages = frame(720, 205, "Languages · LOC")
    for index, (name, amount) in enumerate(entries):
        y = 67 + index * 18
        percent = amount / max_lines * 100
        languages.extend([
            label(28, y+8, name, 10, FG, 550),
            f'<rect x="150" y="{y-1}" width="500" height="9" rx="4.5" fill="{PANEL}"/>',
            f'<rect x="150" y="{y-1}" width="{max(2, 500*percent/100):.2f}" height="9" rx="4.5" fill="{palette[index]}"/>',
            label(680, y+8, f"{amount:,}", 9, FG, 500, "end"),
        ])
    languages.append("</svg>")

    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "github-stats.svg").write_text("\n".join(overview) + "\n", encoding="utf-8")
    (assets / "top-languages.svg").write_text("\n".join(languages) + "\n", encoding="utf-8")
    activity_path = assets / "activity.svg"
    if activity_path.exists():
        activity_path.unlink()
    (assets / "repo-lines.svg").write_text("\n".join(repo_chart) + "\n", encoding="utf-8")


if __name__ == "__main__":
    generate(fetch())
