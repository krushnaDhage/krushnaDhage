"""Generate Tokyo Night themed GitHub stats and top languages SVG cards."""

from __future__ import annotations

import html
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

USERNAME = os.environ.get("GITHUB_USERNAME", "krushnaDhage")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
ROOT_DIR = Path(__file__).resolve().parents[2]
ASSETS_DIR = ROOT_DIR / "assets"

LANG_COLORS = {
    "Java": "#7AA2F7",
    "TypeScript": "#7DCFFF",
    "JavaScript": "#E0AF68",
    "Python": "#9ECE6A",
    "C": "#BB9AF7",
    "HTML": "#F7768E",
    "CSS": "#73DACA",
    "Shell": "#9ECE6A",
    "Dockerfile": "#7DCFFF",
}
FALLBACK_PALETTE = ["#7AA2F7", "#7DCFFF", "#BB9AF7", "#9ECE6A", "#E0AF68", "#F7768E"]


def _request_json(url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> Any:
    headers = {
        "User-Agent": "krushnaDhage-profile-stats",
        "Accept": "application/vnd.github+json",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"

    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_graphql_stats(username: str) -> dict[str, Any] | None:
    if not TOKEN:
        return None
    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
          totalCount
          nodes {
            name
            stargazerCount
            forkCount
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name }
              }
            }
          }
        }
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
          restrictedContributionsCount
          contributionCalendar {
            totalContributions
          }
        }
      }
    }
    """
    try:
        res = _request_json("https://api.github.com/graphql", method="POST", payload={"query": query, "variables": {"login": username}})
        user = res.get("data", {}).get("user")
        if not user:
            return None

        repos = user["repositories"]["nodes"]
        total_stars = sum(r.get("stargazerCount", 0) for r in repos)
        total_forks = sum(r.get("forkCount", 0) for r in repos)
        lang_bytes: dict[str, int] = {}
        for r in repos:
            for edge in r.get("languages", {}).get("edges", []):
                name = edge["node"]["name"]
                lang_bytes[name] = lang_bytes.get(name, 0) + int(edge["size"])

        cc = user["contributionsCollection"]
        return {
            "public_repos": user["repositories"]["totalCount"],
            "followers": user["followers"]["totalCount"],
            "stars": total_stars,
            "forks": total_forks,
            "commits": cc.get("totalCommitContributions", 0),
            "prs": cc.get("totalPullRequestContributions", 0),
            "issues": cc.get("totalIssueContributions", 0),
            "total_contributions": cc.get("contributionCalendar", {}).get("totalContributions", 0),
            "languages": lang_bytes,
            "mode": "graphql",
        }
    except Exception:
        return None


def fetch_rest_stats(username: str) -> dict[str, Any]:
    user = _request_json(f"https://api.github.com/users/{username}")
    repos = _request_json(f"https://api.github.com/users/{username}/repos?per_page=100&type=owner")
    own_repos = [r for r in repos if not r.get("fork", False)]

    lang_bytes: dict[str, int] = {}
    for repo in own_repos:
        lang_url = repo.get("languages_url")
        if not lang_url:
            continue
        try:
            langs = _request_json(lang_url)
            for lang, size in langs.items():
                lang_bytes[lang] = lang_bytes.get(lang, 0) + int(size)
        except urllib.error.HTTPError:
            primary = repo.get("language")
            if primary:
                lang_bytes[primary] = lang_bytes.get(primary, 0) + max(int(repo.get("size", 1)) * 1024, 1)

    return {
        "public_repos": int(user.get("public_repos", len(own_repos))),
        "followers": int(user.get("followers", 0)),
        "stars": sum(int(r.get("stargazers_count", 0)) for r in own_repos),
        "forks": sum(int(r.get("forks_count", 0)) for r in own_repos),
        "commits": None,
        "prs": None,
        "issues": None,
        "total_contributions": None,
        "languages": lang_bytes,
        "mode": "rest",
    }


def render_stats_svg(stats: dict[str, Any], updated_str: str) -> str:
    if stats["mode"] == "graphql" and stats["total_contributions"] is not None:
        rows = [
            ("Public Repositories", str(stats["public_repos"]), "#7AA2F7"),
            ("Yearly Contributions", str(stats["total_contributions"]), "#9ECE6A"),
            ("Commit Contributions", str(stats["commits"]), "#7DCFFF"),
            ("Pull Requests & Issues", f"{stats['prs']} / {stats['issues']}", "#BB9AF7"),
            ("Total Stars Earned", str(stats["stars"]), "#E0AF68"),
        ]
    else:
        top_lang = next(iter(sorted(stats["languages"].items(), key=lambda x: x[1], reverse=True)), ("Java", 1))[0]
        rows = [
            ("Public Repositories", str(stats["public_repos"]), "#7AA2F7"),
            ("Primary Language", top_lang, "#7DCFFF"),
            ("Total Stars Earned", str(stats["stars"]), "#E0AF68"),
            ("Total Forks", str(stats["forks"]), "#BB9AF7"),
            ("Followers", str(stats["followers"]), "#9ECE6A"),
        ]

    row_svg = []
    start_y = 74
    for idx, (label, val, color) in enumerate(rows):
        y = start_y + idx * 27
        row_svg.append(
            f'<circle cx="28" cy="{y - 4}" r="3.2" fill="{color}" />'
            f'<text x="42" y="{y}" class="mono" font-size="12.5" fill="#A9B1D6">{html.escape(label)}</text>'
            f'<text x="468" y="{y}" text-anchor="end" class="mono" font-size="13" font-weight="700" fill="#C0CAF5">{html.escape(val)}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 495 225" width="495" height="225" role="img" aria-label="GitHub Engineering Stats">
  <defs>
    <linearGradient id="cardBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0D1117" />
      <stop offset="100%" stop-color="#1A1B26" />
    </linearGradient>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .sans {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }}
  </style>
  <rect x="1" y="1" width="493" height="223" rx="12" fill="url(#cardBg)" stroke="#30363D" stroke-width="1.5" />
  <rect x="20" y="1" width="455" height="2" fill="#7AA2F7" fill-opacity="0.7" />
  <text x="24" y="34" class="sans" font-size="15.5" font-weight="700" fill="#C0CAF5">GitHub Engineering Metrics</text>
  <text x="470" y="34" text-anchor="end" class="mono" font-size="10.5" fill="#7DCFFF">@{html.escape(USERNAME)}</text>
  <line x1="24" y1="47" x2="471" y2="47" stroke="#30363D" stroke-width="1" />
  {''.join(row_svg)}
  <text x="24" y="210" class="mono" font-size="9.5" fill="#565F89">Updated: {html.escape(updated_str)} • Source: GitHub API</text>
</svg>
"""


def render_languages_svg(lang_bytes: dict[str, int], updated_str: str) -> str:
    sorted_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)
    top_langs = sorted_langs[:6]
    total = sum(v for _, v in top_langs) or 1

    bar_x = 24
    bar_width = 447
    bar_segments = []
    legend_items = []

    cursor_x = float(bar_x)
    for idx, (lang, size) in enumerate(top_langs):
        pct = (size / total) * 100.0
        seg_w = (size / total) * bar_width
        color = LANG_COLORS.get(lang, FALLBACK_PALETTE[idx % len(FALLBACK_PALETTE)])
        if idx == len(top_langs) - 1:
            seg_w = (bar_x + bar_width) - cursor_x
        bar_segments.append(
            f'<rect x="{cursor_x:.2f}" y="66" width="{max(seg_w, 1.5):.2f}" height="10" fill="{color}" />'
        )
        cursor_x += seg_w

        col = idx % 2
        row = idx // 2
        lx = 28 + col * 228
        ly = 110 + row * 31
        legend_items.append(
            f'<circle cx="{lx}" cy="{ly - 4}" r="4.2" fill="{color}" />'
            f'<text x="{lx + 12}" y="{ly}" class="mono" font-size="12" fill="#C0CAF5">{html.escape(lang)}</text>'
            f'<text x="{lx + 198}" y="{ly}" text-anchor="end" class="mono" font-size="11.5" fill="#A9B1D6">{pct:.1f}%</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 495 225" width="495" height="225" role="img" aria-label="Top Languages Across Repositories">
  <defs>
    <linearGradient id="langBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0D1117" />
      <stop offset="100%" stop-color="#1A1B26" />
    </linearGradient>
    <clipPath id="barClip">
      <rect x="24" y="66" width="447" height="10" rx="5" />
    </clipPath>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .sans {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }}
  </style>
  <rect x="1" y="1" width="493" height="223" rx="12" fill="url(#langBg)" stroke="#30363D" stroke-width="1.5" />
  <rect x="20" y="1" width="455" height="2" fill="#BB9AF7" fill-opacity="0.7" />
  <text x="24" y="34" class="sans" font-size="15.5" font-weight="700" fill="#C0CAF5">Language Distribution</text>
  <text x="470" y="34" text-anchor="end" class="mono" font-size="10.5" fill="#BB9AF7">Repositories</text>
  <line x1="24" y1="47" x2="471" y2="47" stroke="#30363D" stroke-width="1" />
  <g clip-path="url(#barClip)">
    {''.join(bar_segments)}
  </g>
  {''.join(legend_items)}
  <text x="24" y="210" class="mono" font-size="9.5" fill="#565F89">Updated: {html.escape(updated_str)} • Aggregated from public repos</text>
</svg>
"""


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    stats = fetch_graphql_stats(USERNAME) or fetch_rest_stats(USERNAME)
    updated_str = datetime.now(timezone.utc).strftime("%Y-%m-%d UTC")

    (ASSETS_DIR / "github-stats.svg").write_text(render_stats_svg(stats, updated_str), encoding="utf-8")
    (ASSETS_DIR / "top-languages.svg").write_text(render_languages_svg(stats["languages"], updated_str), encoding="utf-8")
    print(f"Generated stats SVGs for {USERNAME} (mode={stats['mode']})")


if __name__ == "__main__":
    main()

