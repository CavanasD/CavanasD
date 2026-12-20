#!/usr/bin/env python3
"""Self-hosted GitHub stats card generator matching github-stats-extended layout.

Privacy guarantee:
- Private repositories are aggregated into numeric totals only.
- No private repository names are ever written into the output SVGs or logs.

Star aggregation modes (env: STAR_MODE):
- "write" (default): owned non-fork repos + contributed non-fork repos with WRITE/MAINTAIN/ADMIN access (e.g. DevvveQ/WeQ).
- "all": owned non-fork repos + all repositoriesContributedTo (incl. upstream PR/issue repos).
- "owned": owned non-fork repos only (public + private).
"""

import datetime as dt
import json
import math
import os
import sys
import urllib.error
import urllib.request
from html import escape
from pathlib import Path


USERNAME = os.environ.get("STATS_USERNAME", "CavanasD")
DISPLAY_NAME = os.environ.get("STATS_DISPLAY_NAME", "")
STAR_MODE = os.environ.get("STAR_MODE", "write").strip().lower()
OUT_DIR = Path(os.environ.get("STATS_OUT_DIR", ".github/cards"))

BATCH_SIZE = 15
WRITE_PERMISSIONS = {"ADMIN", "MAINTAIN", "WRITE"}

# Themes copied from stats-organization/github-stats-extended (default & dark_github)
THEMES = {
    "light": {
        "bg": "#fffefe",
        "border": "#e4e2e2",
        "title": "#2f80ed",
        "text": "#434d58",
        "ring": "#2f80ed",
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#3d444d",
        "title": "#4493f8",
        "text": "#c9d1d9",
        "ring": "#4493f8",
    },
}


def graphql(query, token):
    payload = json.dumps({"query": query}).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/vnd.github+json",
        "User-Agent": "CavanasD-stats-card-generator",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.loads(res.read().decode("utf-8"))
    if body.get("errors"):
        messages = "; ".join(err.get("message", str(err)) for err in body["errors"])
        raise RuntimeError(f"GraphQL error: {messages}")
    return body["data"]


def select_token():
    for key in ("STATS_TOKEN", "GH_STATS_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(key, "").strip()
        if value:
            return value, key
    return "", ""


def is_user_token(token):
    if not token:
        return False
    try:
        login = graphql("query { viewer { login } }", token)["viewer"]["login"]
        return login.lower() == USERNAME.lower()
    except Exception:
        return False


def fetch_paginated_repos(query_builder, root_key, conn_key, token):
    nodes = []
    cursor = None
    while True:
        after = f', after: "{cursor}"' if cursor else ""
        data = graphql(query_builder(after), token)
        conn = data[root_key][conn_key]
        nodes.extend(conn.get("nodes") or [])
        page = conn.get("pageInfo") or {}
        if not page.get("hasNextPage") or not page.get("endCursor"):
            break
        cursor = page["endCursor"]
    return nodes


def scan_default_branch_commits(repos, author_id, since_iso, token):
    items = [r for r in repos if r and r.get("defaultBranchRef")]
    counts = {}
    for i in range(0, len(items), BATCH_SIZE):
        batch = items[i : i + BATCH_SIZE]
        parts = []
        for idx, repo in enumerate(batch):
            owner, name = repo["nameWithOwner"].split("/", 1)
            parts.append(
                f"r{idx}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{"
                f" defaultBranchRef {{ target {{ ... on Commit {{"
                f' history(since: "{since_iso}", author: {{id: "{author_id}"}}) {{ totalCount }}'
                f" }} }} }} }}"
            )
        try:
            res = graphql("query {\n" + "\n".join(parts) + "\n}", token)
        except Exception as exc:
            print(f"Warning: commit scan batch failed: {exc}", file=sys.stderr)
            continue
        for idx, repo in enumerate(batch):
            node = res.get(f"r{idx}")
            if not node or not node.get("defaultBranchRef"):
                continue
            target = node["defaultBranchRef"].get("target")
            if not target or "history" not in target:
                continue
            total = int(target["history"].get("totalCount") or 0)
            if total > 0:
                counts[repo["nameWithOwner"]] = total
    return counts


def collect_stats():
    token, token_source = select_token()
    if not token:
        print("Error: no GitHub token found in environment.", file=sys.stderr)
        sys.exit(1)

    has_private_access = is_user_token(token)
    now = dt.datetime.now(dt.timezone.utc)
    since_iso = (now - dt.timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")

    if has_private_access:
        root_expr, root_key = "viewer", "viewer"
        print(f"Using user token ({token_source}); private repos enabled.")
    else:
        root_expr, root_key = f"user(login: {json.dumps(USERNAME)})", "user"
        print(f"Token ({token_source}) is not a user PAT for {USERNAME}; public fallback.")

    summary_query = f"""
    query {{
      {root_expr} {{
        id
        login
        name
        followers {{ totalCount }}
        pullRequests(first: 1) {{ totalCount }}
        issues(first: 1) {{ totalCount }}
        contributionsCollection {{
          totalCommitContributions
          restrictedContributionsCount
          totalPullRequestReviewContributions
          commitContributionsByRepository(maxRepositories: 100) {{
            repository {{ nameWithOwner isPrivate }}
            contributions {{ totalCount }}
          }}
          pullRequestContributionsByRepository(maxRepositories: 100) {{
            repository {{ nameWithOwner isPrivate }}
            contributions {{ totalCount }}
          }}
          issueContributionsByRepository(maxRepositories: 100) {{
            repository {{ nameWithOwner isPrivate }}
            contributions {{ totalCount }}
          }}
        }}
      }}
    }}
    """
    summary = graphql(summary_query, token)[root_key]
    cc = summary["contributionsCollection"]
    author_id = summary["id"]
    display_name = DISPLAY_NAME or summary.get("name") or summary["login"]

    perm_field = "viewerPermission" if has_private_access else ""
    owned_repos = fetch_paginated_repos(
        lambda after: f"""
        query {{
          {root_expr} {{
            repositories(first: 100, ownerAffiliations: OWNER, isFork: false{after}) {{
              pageInfo {{ hasNextPage endCursor }}
              nodes {{
                nameWithOwner
                isPrivate
                isFork
                stargazerCount
                {perm_field}
                defaultBranchRef {{ name }}
              }}
            }}
          }}
        }}
        """,
        root_key,
        "repositories",
        token,
    )

    contrib_repos = fetch_paginated_repos(
        lambda after: f"""
        query {{
          {root_expr} {{
            repositoriesContributedTo(
              first: 100,
              includeUserRepositories: false,
              contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]{after}
            ) {{
              pageInfo {{ hasNextPage endCursor }}
              nodes {{
                nameWithOwner
                isPrivate
                isFork
                stargazerCount
                {perm_field}
                defaultBranchRef {{ name }}
              }}
            }}
          }}
        }}
        """,
        root_key,
        "repositoriesContributedTo",
        token,
    )

    extra_repos = []
    if has_private_access:
        extra_repos = fetch_paginated_repos(
            lambda after: f"""
            query {{
              viewer {{
                repositories(
                  first: 100,
                  affiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]{after}
                ) {{
                  pageInfo {{ hasNextPage endCursor }}
                  nodes {{
                    nameWithOwner
                    isPrivate
                    isFork
                    stargazerCount
                    viewerPermission
                    defaultBranchRef {{ name }}
                  }}
                }}
              }}
            }}
            """,
            "viewer",
            "repositories",
            token,
        )

    all_repos_map = {}
    for repo in owned_repos + contrib_repos + extra_repos:
        if repo and repo.get("nameWithOwner"):
            all_repos_map[repo["nameWithOwner"]] = repo

    # Scan default branch commits so private active repos are accurately counted
    commit_scan_counts = scan_default_branch_commits(
        list(all_repos_map.values()), author_id, since_iso, token
    )

    active_repos = set()
    for key in (
        "commitContributionsByRepository",
        "pullRequestContributionsByRepository",
        "issueContributionsByRepository",
    ):
        for item in cc.get(key) or []:
            if int(item["contributions"]["totalCount"] or 0) > 0:
                active_repos.add(item["repository"]["nameWithOwner"])
    for name, cnt in commit_scan_counts.items():
        if cnt > 0:
            active_repos.add(name)

    # Sum stars according to STAR_MODE (deduplicated by nameWithOwner)
    star_repos = {}
    for r in owned_repos:
        if r and not r.get("isFork"):
            star_repos[r["nameWithOwner"]] = int(r.get("stargazerCount") or 0)

    if STAR_MODE == "all":
        for r in contrib_repos:
            if r and not r.get("isFork"):
                star_repos[r["nameWithOwner"]] = int(r.get("stargazerCount") or 0)
    elif STAR_MODE == "write":
        for r in contrib_repos + extra_repos:
            if (
                r
                and not r.get("isFork")
                and r.get("viewerPermission") in WRITE_PERMISSIONS
            ):
                star_repos[r["nameWithOwner"]] = int(r.get("stargazerCount") or 0)

    total_stars = sum(star_repos.values())
    total_commits = int(cc.get("totalCommitContributions") or 0) + int(
        cc.get("restrictedContributionsCount") or 0
    )
    total_prs = int(summary["pullRequests"]["totalCount"] or 0)
    total_issues = int(summary["issues"]["totalCount"] or 0)
    total_reviews = int(cc.get("totalPullRequestReviewContributions") or 0)
    followers = int(summary["followers"]["totalCount"] or 0)
    contributed_to = len(active_repos)

    rank_level, rank_percentile = calculate_rank(
        commits=total_commits,
        prs=total_prs,
        issues=total_issues,
        reviews=total_reviews,
        stars=total_stars,
        followers=followers,
    )

    return {
        "display_name": display_name,
        "stars": total_stars,
        "commits": total_commits,
        "prs": total_prs,
        "issues": total_issues,
        "contributed_to": contributed_to,
        "rank_level": rank_level,
        "rank_percentile": rank_percentile,
        "star_mode": STAR_MODE,
        "has_private_access": has_private_access,
    }


def exponential_cdf(x):
    return 1.0 - 2.0 ** (-x)


def log_normal_cdf(x):
    return x / (1.0 + x)


def calculate_rank(commits, prs, issues, reviews, stars, followers):
    """Exact rank formula copied from stats-organization/github-stats-extended."""
    weighted = (
        2 * exponential_cdf(commits / 250)
        + 3 * exponential_cdf(prs / 50)
        + 1 * exponential_cdf(issues / 25)
        + 1 * exponential_cdf(reviews / 2)
        + 4 * log_normal_cdf(stars / 50)
        + 1 * log_normal_cdf(followers / 10)
    ) / 12.0
    rank = (1.0 - weighted) * 100.0
    thresholds = [1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100]
    levels = ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"]
    for limit, level in zip(thresholds, levels):
        if rank <= limit:
            return level, rank
    return "C", rank


def format_num(value):
    return f"{int(value):,}"


def render_svg(stats, theme_name):
    t = THEMES[theme_name]
    width = 450
    height = 195
    line_height = 25
    title = f"{stats['display_name']}'s GitHub Stats"

    radius = 40
    circumference = 2 * math.pi * radius
    progress = max(0.0, min(100.0, 100.0 - stats["rank_percentile"]))
    dash_offset = ((100.0 - progress) / 100.0) * circumference

    rows = [
        ("Total Stars Earned:", format_num(stats["stars"])),
        ("Total Commits (last year):", format_num(stats["commits"])),
        ("Total PRs:", format_num(stats["prs"])),
        ("Total Issues:", format_num(stats["issues"])),
        ("Contributed to (last year):", format_num(stats["contributed_to"])),
    ]

    rows_svg = []
    for idx, (label, value) in enumerate(rows):
        y = 12.5 + idx * line_height
        rows_svg.append(
            f'<g transform="translate(0, {y})">'
            f'<g class="stagger" transform="translate(25, 0)">'
            f'<text class="stat bold" y="12.5">{escape(label)}</text>'
            f'<text class="stat bold" x="210" y="12.5">{escape(value)}</text>'
            f"</g></g>"
        )

    return f'''<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="descId">
  <title id="titleId">{escape(title)}</title>
  <desc id="descId">Total Stars Earned: {stats["stars"]}, Total Commits (last year): {stats["commits"]}, Total PRs: {stats["prs"]}, Total Issues: {stats["issues"]}, Contributed to (last year): {stats["contributed_to"]}</desc>
  <style>
    .header {{
      font: 600 18px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {t["title"]};
    }}
    .stat {{
      font: 600 14px 'Segoe UI', Ubuntu, "Helvetica Neue", Sans-Serif;
      fill: {t["text"]};
    }}
    .bold {{ font-weight: 700; }}
    .rank-text {{
      font: 800 24px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: {t["text"]};
      dominant-baseline: central;
    }}
    .rank-circle-rim {{
      stroke: {t["ring"]};
      fill: none;
      stroke-width: 6;
      opacity: 0.2;
    }}
    .rank-circle {{
      stroke: {t["ring"]};
      stroke-dasharray: {circumference:.2f};
      stroke-dashoffset: {dash_offset:.2f};
      fill: none;
      stroke-width: 6;
      stroke-linecap: round;
      opacity: 0.8;
      transform-origin: -10px 8px;
      transform: rotate(-90deg);
    }}
  </style>

  <rect x="0.5" y="0.5" rx="4.5" height="{height - 1}" stroke="{t["border"]}" width="{width - 1}" fill="{t["bg"]}" stroke-opacity="1"/>

  <g transform="translate(25, 35)">
    <text x="0" y="0" class="header">{escape(title)}</text>
  </g>

  <g transform="translate(0, 55)">
    <g transform="translate(365, 47.5)">
      <circle class="rank-circle-rim" cx="-10" cy="8" r="{radius}"/>
      <circle class="rank-circle" cx="-10" cy="8" r="{radius}"/>
      <g class="rank-text">
        <text x="-10" y="8" text-anchor="middle" dominant-baseline="central">{escape(stats["rank_level"])}</text>
      </g>
    </g>
    <svg x="0" y="0">
      {''.join(rows_svg)}
    </svg>
  </g>
</svg>
'''


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stats = collect_stats()
    for theme_name in THEMES:
        svg = render_svg(stats, theme_name)
        out_path = OUT_DIR / f"stats-{theme_name}.svg"
        out_path.write_text(svg, encoding="utf-8", newline="\n")
        print(f"Wrote {out_path}")
    print(
        f"Summary (star_mode={stats['star_mode']}, private={stats['has_private_access']}): "
        f"stars={stats['stars']}, commits={stats['commits']}, prs={stats['prs']}, "
        f"issues={stats['issues']}, contributed_to={stats['contributed_to']}, "
        f"rank={stats['rank_level']} ({stats['rank_percentile']:.1f}%)"
    )


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as exc:
        print(f"GitHub API error: {exc.code} {exc.reason}", file=sys.stderr)
        print(exc.read().decode("utf-8", errors="replace"), file=sys.stderr)
        raise
