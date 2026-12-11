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


def svg_text(x, y, value, size=13, color="#e2e2ea", anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'text-anchor="{anchor}" font-family="monospace" xml:space="preserve">'
            f'{escape(str(value))}</text>')


def ascii_card(title, rows, footer, height, row_gap=29):
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="720" height="{height}" viewBox="0 0 720 {height}">',
        '<rect width="720" height="{}" fill="#101018"/>'.format(height),
        '<g font-family="monospace" xml:space="preserve">',
        f'<g fill="{PINK}" font-size="13">',
        svg_text(12, 18, f"+--[ {title} ]" + "-" * max(1, 87 - len(title)) + "+", 13, PINK),
        svg_text(12, height - 6, "+" + "-" * 87 + "+", 13, PINK),
        '</g>',
    ]
    for index, row in enumerate(rows):
        parts.append(svg_text(12, 43 + index * row_gap, "| " + row, 13))
    parts.append(svg_text(12, height - 25, footer, 11, MUTED))
    parts.extend(['</g>', '</svg>'])
    return "\n".join(parts) + "\n"


def ascii_bar(value, maximum, width):
    filled = min(width, max(1, round(width * value / maximum))) if maximum else 0
    return "#" * filled + "." * (width - filled)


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

    overview = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="116" viewBox="0 0 720 116">',
        '<rect width="720" height="116" fill="#101018"/>',
        '<g font-family="monospace" xml:space="preserve">',
        f'<g fill="{PINK}" font-size="13">',
        svg_text(12, 18, "+--[ OVERVIEW ]-------------------------------------------------------------------------+", 13, PINK),
        svg_text(12, 39, "|", 13, PINK),
        svg_text(708, 39, "|", 13, PINK, "end"),
        svg_text(12, 88, "+" + "-" * 87 + "+", 13, PINK),
        '</g>',
        '<g font-size="12" text-anchor="middle">',
        f'<g fill="{PINK}">',
    ]
    positions = [81.6, 220.8, 360, 499.2, 638.4]
    for (name, _, _), x in zip(stats, positions):
        overview.append(svg_text(x, 39, name, 12, PINK, "middle"))
    overview.extend(['</g>', '<g font-size="19" font-weight="bold">'])
    for (_, value, color), x in zip(stats, positions):
        overview.append(svg_text(x, 68, f"{value:,}", 19, color, "middle"))
    overview.extend([
        '</g>', '</g>',
        svg_text(12, 108, "[ GITHUB PROFILE STATISTICS ]", 10, MUTED),
        '</g>', '</svg>',
    ])

    repository_stats, language_lines = repository_code_stats(nodes)
    repo_max = max((lines for _, lines in repository_stats), default=1)
    repo_rows = []
    for name, lines in repository_stats:
        safe_name = name if len(name) <= 27 else name[:24] + "..."
        row = f"{safe_name:<27} [{ascii_bar(lines, repo_max, 40)}] {lines:>7,} |"
        repo_rows.append(row)
    repo_height = max(150, 76 + len(repo_rows) * 29)
    repo_svg = ascii_card(
        "REPOSITORY LOC",
        repo_rows,
        "[ TOP REPOSITORIES BY LINES OF CODE ]",
        repo_height,
    )

    entries = language_lines.most_common(7)
    language_max = max((amount for _, amount in entries), default=1)
    language_rows = []
    for name, amount in entries:
        row = f"{name:<11} [{ascii_bar(amount, language_max, 60)}] {amount:>7,} |"
        language_rows.append(row)
    language_svg = ascii_card(
        "LANGUAGES / LOC",
        language_rows,
        "[ SOURCE: REPOSITORY LINE COUNTS ]",
        max(227, 76 + len(language_rows) * 23),
        row_gap=23,
    )

    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "github-stats.svg").write_text("\n".join(overview) + "\n", encoding="utf-8")
    (assets / "top-languages.svg").write_text(language_svg, encoding="utf-8")
    activity_path = assets / "activity.svg"
    if activity_path.exists():
        activity_path.unlink()
    (assets / "repo-lines.svg").write_text(repo_svg, encoding="utf-8")


if __name__ == "__main__":
    generate(fetch())
