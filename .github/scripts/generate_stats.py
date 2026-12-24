#!/usr/bin/env python3
"""Generate dark & light GitHub profile stats and contribution aura SVGs.

Uses only the Python standard library so GitHub Actions needs zero extra packages.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USERNAME = os.environ.get("PROFILE_USERNAME", "omsudhamsh")

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    createdAt
    followers { totalCount }
    following { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        forkCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""

LANG_PALETTE_DARK = {
    "Python": "#dfff5b",
    "JavaScript": "#c4b5fd",
    "TypeScript": "#7dd3fc",
    "HTML": "#fda4af",
    "CSS": "#93c5fd",
    "Java": "#fdba74",
    "C": "#a5b4fc",
    "Shell": "#86efac",
    "PowerShell": "#a78bfa",
}

LANG_PALETTE_LIGHT = {
    "Python": "#5c7d00",
    "JavaScript": "#6d52d6",
    "TypeScript": "#0284c7",
    "HTML": "#e11d48",
    "CSS": "#2563eb",
    "Java": "#ea580c",
    "C": "#4f46e5",
    "Shell": "#16a34a",
    "PowerShell": "#7c3aed",
}


def fetch_github_data(token: str, username: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{username}-profile-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")
    return data


def compute_metrics(raw: dict) -> dict:
    user = raw["data"]["user"]
    repos = user["repositories"]["nodes"]
    public_repos = user["repositories"]["totalCount"]
    total_stars = sum(r.get("stargazerCount", 0) for r in repos)
    total_forks = sum(r.get("forkCount", 0) for r in repos)

    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    total_contribs = cal["totalContributions"]
    commits = cc["totalCommitContributions"]
    prs = cc["totalPullRequestContributions"]
    weeks = cal["weeks"]

    days = [d for w in weeks for d in w["contributionDays"]]
    active_days = sum(1 for d in days if d["contributionCount"] > 0)

    longest_streak = 0
    run = 0
    for d in days:
        if d["contributionCount"] > 0:
            run += 1
            if run > longest_streak:
                longest_streak = run
        else:
            run = 0

    lang_sizes: dict[str, int] = {}
    for r in repos:
        for edge in r.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            lang_sizes[name] = lang_sizes.get(name, 0) + edge["size"]

    total_bytes = sum(lang_sizes.values()) or 1
    top_langs = sorted(lang_sizes.items(), key=lambda kv: -kv[1])
    display_langs = []
    other_bytes = 0
    for idx, (name, size) in enumerate(top_langs):
        if idx < 4:
            display_langs.append((name, size / total_bytes * 100.0))
        else:
            other_bytes += size
    if other_bytes > 0:
        display_langs.append(("Other", other_bytes / total_bytes * 100.0))

    created_raw = user.get("createdAt", "2023-01-01T00:00:00Z")
    joined_year = created_raw[:4]

    return {
        "login": user.get("login", USERNAME),
        "public_repos": public_repos,
        "followers": user["followers"]["totalCount"],
        "total_stars": total_stars,
        "total_forks": total_forks,
        "total_contribs": total_contribs,
        "commits": commits,
        "prs": prs,
        "active_days": active_days,
        "longest_streak": longest_streak,
        "languages": display_langs,
        "weeks": weeks,
        "joined_year": joined_year,
        "updated_label": datetime.now(timezone.utc).strftime("%b %Y"),
    }


def render_stats_svg(metrics: dict, mode: str) -> str:
    dark = mode == "dark"
    if dark:
        bg1, bg2 = "#0b0b0c", "#111114"
        card_bg = "#131317"
        tile_bg = "#18181d"
        border = "#24242b"
        tile_border = "#282831"
        ink = "#f3f2ee"
        muted = "#8d8d94"
        accent = "#dfff5b"
        accent2 = "#c4b5fd"
        track = "#212128"
        palette = LANG_PALETTE_DARK
        fallback_color = "#71717a"
    else:
        bg1, bg2 = "#faf9f5", "#f4f3ed"
        card_bg = "#ffffff"
        tile_bg = "#f7f6f0"
        border = "#dfddd3"
        tile_border = "#e7e5dc"
        ink = "#111113"
        muted = "#63635c"
        accent = "#4e6d00"
        accent2 = "#6d52d6"
        track = "#e9e7de"
        palette = LANG_PALETTE_LIGHT
        fallback_color = "#8f8f88"

    tiles = [
        ("CONTRIBUTIONS (1Y)", str(metrics["total_contribs"]), accent),
        ("PUBLIC REPOS", str(metrics["public_repos"]), ink),
        ("COMMITS (1Y)", str(metrics["commits"]), accent2),
        ("ACTIVE DAYS", str(metrics["active_days"]), ink),
    ]

    tile_xml = []
    for i, (label, val, color) in enumerate(tiles):
        x = 18 + (i % 2) * 234
        y = 50 + (i // 2) * 66
        tile_xml.append(
            f'<rect x="{x}" y="{y}" width="222" height="56" rx="12" fill="{tile_bg}" stroke="{tile_border}" stroke-width="1"/>'
            f'<text x="{x + 14}" y="{y + 20}" class="mono" font-size="9.5" fill="{muted}" letter-spacing="0.9">{html.escape(label)}</text>'
            f'<text x="{x + 14}" y="{y + 45}" class="sans" font-size="24" font-weight="700" fill="{color}" letter-spacing="-0.6">{html.escape(val)}</text>'
        )

    bar_total_w = 304
    bar_x = 18
    bar_segs = []
    legend_xml = []
    offset = 0.0
    langs = metrics["languages"]
    for i, (name, pct) in enumerate(langs):
        color = palette.get(name, fallback_color)
        seg_w = max(4.0, (pct / 100.0) * bar_total_w)
        if i == len(langs) - 1:
            seg_w = max(4.0, bar_total_w - offset)
        bar_segs.append(
            f'<rect x="{bar_x + offset:.1f}" y="54" width="{seg_w:.1f}" height="12" fill="{color}"/>'
        )
        offset += seg_w

        ly = 90 + i * 21
        legend_xml.append(
            f'<circle cx="24" cy="{ly - 4}" r="4.5" fill="{color}"/>'
            f'<text x="37" y="{ly}" class="sans" font-size="12.5" font-weight="500" fill="{ink}">{html.escape(name)}</text>'
            f'<text x="322" y="{ly}" text-anchor="end" class="mono" font-size="11.5" fill="{muted}">{pct:.1f}%</text>'
        )

    foot_text = (
        f"STARS {metrics['total_stars']}  ·  FORKS {metrics['total_forks']}"
        f"  ·  PULL REQUESTS {metrics['prs']}  ·  FOLLOWERS {metrics['followers']}"
        f"  ·  BUILDING SINCE {metrics['joined_year']}"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="240" viewBox="0 0 880 240" fill="none">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="880" y2="240" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{bg1}"/>
      <stop offset="100%" stop-color="{bg2}"/>
    </linearGradient>
    <clipPath id="barClip">
      <rect x="18" y="54" width="{bar_total_w}" height="12" rx="6"/>
    </clipPath>
    <linearGradient id="barShine" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#ffffff" stop-opacity="0.38"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <style>
    .sans {{ font-family: ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace; }}
    .pulse {{ animation: p 2.8s ease-in-out infinite; }}
    @keyframes p {{ 0%, 100% {{ opacity: 0.55; }} 50% {{ opacity: 1; }} }}
    .bar-scan {{ animation: bscan 5.5s ease-in-out infinite; }}
    @keyframes bscan {{ 0% {{ transform: translateX(-80px); opacity: 0; }} 20%, 80% {{ opacity: 0.9; }} 100% {{ transform: translateX(340px); opacity: 0; }} }}
  </style>

  <rect x="0.5" y="0.5" width="879" height="239" rx="20" fill="url(#bg)" stroke="{border}" stroke-width="1"/>

  <!-- Left panel: Engineering Snapshot -->
  <g transform="translate(18, 16)">
    <rect x="0" y="0" width="490" height="184" rx="15" fill="{card_bg}" stroke="{border}" stroke-width="1"/>
    <circle cx="23" cy="27" r="4" fill="{accent}" class="pulse"/>
    <text x="35" y="31" class="mono" font-size="11" fill="{ink}" letter-spacing="1.2">ENGINEERING SNAPSHOT</text>
    <text x="472" y="31" text-anchor="end" class="mono" font-size="10" fill="{muted}">updated {html.escape(metrics['updated_label'])}</text>
    {''.join(tile_xml)}
  </g>

  <!-- Right panel: Language Aura -->
  <g transform="translate(522, 16)">
    <rect x="0" y="0" width="340" height="184" rx="15" fill="{card_bg}" stroke="{border}" stroke-width="1"/>
    <text x="18" y="31" class="mono" font-size="11" fill="{ink}" letter-spacing="1.2">LANGUAGE MIX</text>
    <text x="322" y="31" text-anchor="end" class="mono" font-size="10" fill="{muted}">owned repos</text>

    <rect x="18" y="54" width="{bar_total_w}" height="12" rx="6" fill="{track}"/>
    <g clip-path="url(#barClip)">
      {''.join(bar_segs)}
      <rect x="18" y="54" width="70" height="12" fill="url(#barShine)" class="bar-scan"/>
    </g>

    {''.join(legend_xml)}
  </g>

  <!-- Bottom summary strip -->
  <text x="440" y="222" text-anchor="middle" class="mono" font-size="10" fill="{muted}" letter-spacing="0.9">{html.escape(foot_text)}</text>
</svg>
"""


def render_activity_svg(metrics: dict, mode: str) -> str:
    dark = mode == "dark"
    if dark:
        bg1, bg2 = "#0b0b0c", "#101014"
        border = "#24242b"
        ink = "#f3f2ee"
        muted = "#8d8d94"
        accent = "#dfff5b"
        pill_bg = "#15151a"
        pill_border = "#2c3118"
        levels = ["#19191f", "#343d14", "#647a1c", "#a3c933", "#dfff5b"]
        cell_stroke = "#23232a"
        glow_opacity = "0.14"
    else:
        bg1, bg2 = "#faf9f5", "#f3f2ec"
        border = "#dfddd3"
        ink = "#111113"
        muted = "#63635c"
        accent = "#4e6d00"
        pill_bg = "#eef9b8"
        pill_border = "#c8df66"
        levels = ["#ebe9e1", "#dce8a3", "#b8d65a", "#83a91c", "#4e6d00"]
        cell_stroke = "#e0ded4"
        glow_opacity = "0.22"

    weeks = metrics["weeks"][-53:]
    cell = 11
    gap = 4
    step = cell + gap
    grid_x = 58
    grid_y = 58

    month_labels = []
    last_month = None
    for wi, week in enumerate(weeks):
        days = week["contributionDays"]
        if not days:
            continue
        m_str = days[0]["date"][:7]
        if m_str != last_month:
            last_month = m_str
            try:
                m_label = datetime.strptime(m_str, "%Y-%m").strftime("%b")
            except ValueError:
                m_label = m_str[5:]
            # Avoid overlapping first label if very close to second month
            if wi == 0 and len(weeks) > 1 and weeks[1]["contributionDays"]:
                next_m = weeks[1]["contributionDays"][0]["date"][:7]
                if next_m != m_str:
                    continue
            mx = grid_x + wi * step
            month_labels.append(
                f'<text x="{mx}" y="49" class="mono" font-size="9.5" fill="{muted}">{m_label}</text>'
            )

    day_labels = [
        (1, "Mon"),
        (3, "Wed"),
        (5, "Fri"),
    ]
    day_label_xml = [
        f'<text x="{grid_x - 10}" y="{grid_y + idx * step + 9}" text-anchor="end" class="mono" font-size="9" fill="{muted}">{label}</text>'
        for idx, label in day_labels
    ]

    rects = []
    for wi, week in enumerate(weeks):
        for di, day in enumerate(week["contributionDays"]):
            c = day["contributionCount"]
            if c == 0:
                lvl = 0
            elif c <= 2:
                lvl = 1
            elif c <= 5:
                lvl = 2
            elif c <= 9:
                lvl = 3
            else:
                lvl = 4
            rx = grid_x + wi * step
            ry = grid_y + di * step
            stroke_attr = f' stroke="{cell_stroke}" stroke-width="0.6"' if lvl == 0 else ""
            title = html.escape(f"{day['date']}: {c} contribution{'s' if c != 1 else ''}")
            rects.append(
                f'<rect x="{rx}" y="{ry}" width="{cell}" height="{cell}" rx="2.8" fill="{levels[lvl]}"{stroke_attr}><title>{title}</title></rect>'
            )

    legend_rects = []
    lx0 = 758
    for i, col in enumerate(levels):
        legend_rects.append(
            f'<rect x="{lx0 + i * 14}" y="177" width="10" height="10" rx="2.2" fill="{col}"/>'
        )

    pill_text = f"{metrics['total_contribs']} contributions · peak {metrics['longest_streak']}d streak"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="206" viewBox="0 0 880 206" fill="none">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="880" y2="206" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{bg1}"/>
      <stop offset="100%" stop-color="{bg2}"/>
    </linearGradient>
    <linearGradient id="sweep" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{accent}" stop-opacity="{glow_opacity}"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="gridClip">
      <rect x="{grid_x}" y="{grid_y}" width="{len(weeks) * step - gap}" height="{7 * step - gap}" rx="4"/>
    </clipPath>
  </defs>
  <style>
    .mono {{ font-family: ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace; }}
    .aura-scan {{ animation: scan 7.5s ease-in-out infinite; }}
    @keyframes scan {{
      0% {{ transform: translateX(-180px); opacity: 0; }}
      15%, 85% {{ opacity: 1; }}
      100% {{ transform: translateX(920px); opacity: 0; }}
    }}
  </style>

  <rect x="0.5" y="0.5" width="879" height="205" rx="20" fill="url(#bg)" stroke="{border}" stroke-width="1"/>

  <text x="28" y="30" class="mono" font-size="11" fill="{ink}" letter-spacing="1.2">✦ CONTRIBUTION AURA · LAST 12 MONTHS</text>

  <rect x="594" y="13" width="258" height="24" rx="12" fill="{pill_bg}" stroke="{pill_border}" stroke-width="1"/>
  <text x="723" y="29" text-anchor="middle" class="mono" font-size="10.2" fill="{accent}" letter-spacing="0.2">{html.escape(pill_text)}</text>

  {''.join(month_labels)}
  {''.join(day_label_xml)}

  <g clip-path="url(#gridClip)">
    {''.join(rects)}
    <rect x="0" y="{grid_y}" width="160" height="{7 * step}" fill="url(#sweep)" class="aura-scan"/>
  </g>

  <text x="28" y="186" class="mono" font-size="9.5" fill="{muted}">@{html.escape(metrics['login'])} · live GitHub GraphQL snapshot</text>
  <text x="750" y="186" text-anchor="end" class="mono" font-size="9.5" fill="{muted}">Less</text>
  {''.join(legend_rects)}
  <text x="836" y="186" class="mono" font-size="9.5" fill="{muted}">More</text>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", help="Read GraphQL JSON from a local file instead of calling GitHub API")
    parser.add_argument("--out-dir", default="assets", help="Output directory for SVG files")
    args = parser.parse_args()

    if args.input:
        raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("Missing GITHUB_TOKEN or --input file", file=sys.stderr)
            return 1
        raw = fetch_github_data(token, USERNAME)

    metrics = compute_metrics(raw)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    for mode in ("dark", "light"):
        (out / f"stats-{mode}.svg").write_text(render_stats_svg(metrics, mode), encoding="utf-8")
        (out / f"activity-{mode}.svg").write_text(render_activity_svg(metrics, mode), encoding="utf-8")

    print(
        f"Generated stats & activity SVGs for @{metrics['login']}: "
        f"{metrics['total_contribs']} contribs, {metrics['public_repos']} repos, "
        f"streak {metrics['longest_streak']}d"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
