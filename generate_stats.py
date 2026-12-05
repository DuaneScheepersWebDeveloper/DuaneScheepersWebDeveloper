"""Generate GitHub stats cards (SVG) for a profile README.

Runs inside GitHub Actions. Uses only the Python standard library.
Writes:
  stats/overview.svg   - stars, commits, PRs, issues, repos, contributions
  stats/languages.svg  - top languages across your public repositories

Environment variables:
  GITHUB_TOKEN  token used to call the GitHub API (provided by Actions)
  GH_USER       GitHub username to build the cards for
"""

import json
import os
import sys
import urllib.request
from html import escape
from pathlib import Path

API_URL = "https://api.github.com/graphql"
OUT_DIR = Path("stats")

# Colours chosen to match GitHub's dark theme
BG = "#0d1117"
BORDER = "#30363d"
TITLE = "#58a6ff"
TEXT = "#c9d1d9"
MUTED = "#8b949e"
ICON = "#58a6ff"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    login
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar { totalContributions }
    }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER,
                 isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def graphql(token, variables):
    body = json.dumps({"query": QUERY, "variables": variables}).encode()
    req = urllib.request.Request(
        API_URL,
        data=body,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-stats-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise RuntimeError(json.dumps(payload["errors"], indent=2))
    return payload["data"]["user"]


def fetch_stats(token, login):
    """Collect all numbers needed for both cards."""
    cursor = None
    stars = 0
    languages = {}  # name -> [bytes, colour]
    user = None
    while True:
        page = graphql(token, {"login": login, "cursor": cursor})
        if page is None:
            raise RuntimeError(f"GitHub user '{login}' not found")
        user = user or page
        repos = page["repositories"]
        for repo in repos["nodes"]:
            stars += repo["stargazerCount"]
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                colour = edge["node"]["color"] or MUTED
                entry = languages.setdefault(name, [0, colour])
                entry[0] += edge["size"]
        if not repos["pageInfo"]["hasNextPage"]:
            break
        cursor = repos["pageInfo"]["endCursor"]

    cc = user["contributionsCollection"]
    return {
        "name": user["name"] or user["login"],
        "stars": stars,
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "prs": user["pullRequests"]["totalCount"],
        "issues": user["issues"]["totalCount"],
        "repos": user["repositories"]["totalCount"],
        "followers": user["followers"]["totalCount"],
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "languages": languages,
    }


def fmt(n):
    if n >= 1000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return str(n)


# Small 16x16 icons (simple shapes, no external assets)
ICONS = {
    "star": "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.75.75 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z",
    "commit": "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
    "pr": "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354Z",
    "issue": "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z",
    "repo": "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z",
    "activity": "M6 2c.306 0 .582.187.696.471L10 10.731l1.304-3.26A.751.751 0 0 1 12 7h3.25a.75.75 0 0 1 0 1.5h-2.742l-1.812 4.528a.751.751 0 0 1-1.392 0L6 4.77 4.696 8.03A.75.75 0 0 1 4 8.5H.75a.75.75 0 0 1 0-1.5h2.742l1.812-4.529A.751.751 0 0 1 6 2Z",
}


def card_frame(width, height, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
  <title>{escape(title)}</title>
  <style>
    .title {{ font: 600 18px {FONT}; fill: {TITLE}; }}
    .label {{ font: 400 14px {FONT}; fill: {TEXT}; }}
    .value {{ font: 700 14px {FONT}; fill: {TEXT}; }}
    .small {{ font: 400 12px {FONT}; fill: {TEXT}; }}
  </style>
  <rect x="0.5" y="0.5" rx="6" width="{width - 1}" height="{height - 1}" fill="{BG}" stroke="{BORDER}"/>
  <text x="25" y="35" class="title">{escape(title)}</text>
{body}
</svg>
"""


def overview_svg(s):
    rows = [
        ("star", "Total stars earned", s["stars"]),
        ("commit", "Commits (last year)", s["commits"]),
        ("pr", "Pull requests", s["prs"]),
        ("issue", "Issues", s["issues"]),
        ("repo", "Public repositories", s["repos"]),
        ("activity", "Contributions (last year)", s["contributions"]),
    ]
    parts = []
    for i, (icon, label, value) in enumerate(rows):
        y = 62 + i * 25
        parts.append(
            f'  <g transform="translate(25,{y})">'
            f'<path transform="translate(0,-12)" fill="{ICON}" d="{ICONS[icon]}"/>'
            f'<text x="26" y="0" class="label">{label}:</text>'
            f'<text x="330" y="0" class="value" text-anchor="end">{fmt(value)}</text></g>'
        )
    owner = s["name"] + ("'" if s["name"].endswith("s") else "'s")
    title = f"{owner} GitHub Stats"
    return card_frame(360, 210, title, "\n".join(parts))


def languages_svg(s, count=8):
    langs = sorted(s["languages"].items(), key=lambda kv: kv[1][0], reverse=True)[:count]
    total = sum(v[0] for _, v in langs) or 1
    width, bar_w = 360, 310
    parts = []

    # Stacked progress bar
    parts.append(
        f'  <clipPath id="bar"><rect x="25" y="52" width="{bar_w}" height="8" rx="4"/></clipPath>'
    )
    x = 25.0
    segs = []
    for _, (size, colour) in langs:
        w = bar_w * size / total
        segs.append(f'<rect x="{x:.2f}" y="52" width="{w:.2f}" height="8" fill="{colour}"/>')
        x += w
    parts.append(f'  <g clip-path="url(#bar)">{"".join(segs)}</g>')

    # Two-column legend
    for i, (name, (size, colour)) in enumerate(langs):
        col, row = i % 2, i // 2
        lx = 25 + col * 160
        ly = 85 + row * 25
        pct = 100 * size / total
        parts.append(
            f'  <g transform="translate({lx},{ly})">'
            f'<circle cx="5" cy="-4" r="5" fill="{colour}"/>'
            f'<text x="15" y="0" class="small">{escape(name)} {pct:.1f}%</text></g>'
        )

    rows = max(1, (len(langs) + 1) // 2)
    height = max(210, 85 + rows * 25 + 10)
    if not langs:
        parts.append(f'  <text x="25" y="90" class="small">No language data yet</text>')
    return card_frame(width, height, "Most Used Languages", "\n".join(parts))


def main():
    token = os.environ.get("GITHUB_TOKEN")
    login = os.environ.get("GH_USER")
    if not token or not login:
        sys.exit("GITHUB_TOKEN and GH_USER must be set")
    stats = fetch_stats(token, login)
    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "overview.svg").write_text(overview_svg(stats), encoding="utf-8")
    (OUT_DIR / "languages.svg").write_text(languages_svg(stats), encoding="utf-8")
    print(f"Updated stats for {login}: {stats['repos']} repos, {stats['stars']} stars, "
          f"{len(stats['languages'])} languages")


if __name__ == "__main__":
    main()
