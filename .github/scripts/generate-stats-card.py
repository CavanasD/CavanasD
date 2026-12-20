#!/usr/bin/env python3
"""Generate dark & light GitHub stats SVG cards including private and contributed repos.

Privacy guarantee:
- Private repositories are aggregated into numeric totals only.
- No private repository names are ever written into the output SVGs or logs.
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
OUT_DIR = Path(os.environ.get("STATS_OUT_DIR", ".github/cards"))

# Public contributed repos to prioritize in the right-hand showcase (never private repos).
FEATURED_PUBLIC_REPOS = [
    "DevvveQ/WeQ",
]
MAX_CONTRIB_ITEMS = 5
BATCH_SIZE = 15

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "divider": "#21262d",
        "title": "#58a6ff",
        "text": "#c9d1d9",
        "label": "#c9d1d9",
        "muted": "#8b949e",
        "accent": "#58a6ff",
        "green": "#3fb950",
        "green_bg": "#12261e",
        "green_border": "#238636",
        "gold": "#e3b341",
        "ring_bg": "#21262d",
        "ring_fg": "#58a6ff",
        "row_bg": "#161b22",
        "row_border": "#21262d",
        "chip_bg": "#161b22",
        "chip_border": "#30363d",
        "icon": "#8b949e",
        "shadow": "#000000",
    },
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "divider": "#e6ebf1",
        "title": "#0969da",
        "text": "#24292f",
        "label": "#24292f",
        "muted": "#57606a",
        "accent": "#0969da",
        "green": "#1a7f37",
        "green_bg": "#dafbe1",
        "green_border": "#82e596",
        "gold": "#9a6700",
        "ring_bg": "#d8e5f8",
        "ring_fg": "#0969da",
        "row_bg": "#f6f8fa",
        "row_border": "#e6ebf1",
        "chip_bg": "#f6f8fa",
        "chip_border": "#d0d7de",
        "icon": "#57606a",
        "shadow": "#6e7781",
    },
}

# Minimal 16x16 Octicon-style paths
ICONS = {
    "star": (
        "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279"
        "l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 "
        "0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327"
        ".668A.75.75 0 0 1 8 .25Z"
    ),
    "commit": (
        "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 "
        "0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z"
    ),
    "pr": (
        "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 "
        "2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 "
        "0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 "
        "0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5"
        ".75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75"
        ".75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z"
    ),
    "issue": (
        "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0Z"
        "M1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z"
    ),
    "review": (
        "M8 2c1.981 0 3.671.992 4.933 2.078 1.27 1.091 2.187 2.345 2.637 3.023a1.62 "
        "1.62 0 0 1 0 1.798c-.45.678-1.367 1.932-2.637 3.023C11.67 13.008 9.981 14 8 "
        "14c-1.981 0-3.671-.992-4.933-2.078C1.797 10.83.88 9.576.43 8.898a1.62 1.62 0 "
        "0 1 0-1.798c.45-.677 1.367-1.931 2.637-3.022C4.33 2.992 6.019 2 8 2ZM1.679 "
        "7.932a.12.12 0 0 0 0 .136c.411.622 1.241 1.75 2.366 2.717C5.176 11.758 6.527 "
        "12.5 8 12.5c1.473 0 2.825-.742 3.955-1.715 1.124-.967 1.954-2.096 2.366-2.717"
        "a.12.12 0 0 0 0-.136c-.412-.621-1.242-1.75-2.366-2.717C10.824 4.242 9.473 "
        "3.5 8 3.5c-1.473 0-2.825.742-3.955 1.715-1.124.967-1.954 2.096-2.366 2.717Z"
        "M8 10a2 2 0 1 1-.001-3.999A2 2 0 0 1 8 10Z"
    ),
    "repo": (
        "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75"
        "h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 "
        "1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 "
        "0 1 4.5 9h8ZM5 12.25a.25.25 0 0 1 .25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25"
        ".25 0 0 1-.4.2l-1.45-1.087a.249.249 0 0 0-.3 0L5.4 15.7a.25.25 0 0 1-.4-.2Z"
    ),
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
    """Return True if token authenticates as USERNAME (can access private repos)."""
    if not token:
        return False
    try:
        data = graphql("query { viewer { login } }", token)
        login = data["viewer"]["login"]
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
    """Count commits authored by author_id on each repo's default branch since since_iso."""
    items = [r for r in repos if r and r.get("defaultBranchRef")]
    counts = {}
    for i in range(0, len(items), BATCH_SIZE):
        batch = items[i : i + BATCH_SIZE]
        parts = []
        for idx, repo in enumerate(batch):
            owner, name = repo["nameWithOwner"].split("/", 1)
            owner_esc = json.dumps(owner)
            name_esc = json.dumps(name)
            parts.append(
                f"r{idx}: repository(owner: {owner_esc}, name: {name_esc}) {{"
                f" defaultBranchRef {{ target {{ ... on Commit {{"
                f' history(since: "{since_iso}", author: {{id: "{author_id}"}}) {{ totalCount }}'
                f" }} }} }} }}"
            )
        query = "query {\n" + "\n".join(parts) + "\n}"
        try:
            res = graphql(query, token)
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
    has_private_access = is_user_token(token)
    if not token:
        print("Error: no GitHub token found in environment.", file=sys.stderr)
        sys.exit(1)

    now = dt.datetime.now(dt.timezone.utc)
    since_iso = (now - dt.timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")

    if has_private_access:
        root_expr = "viewer"
        root_key = "viewer"
        print(f"Using authenticated user token ({token_source}); private stats enabled.")
    else:
        root_expr = f"user(login: {json.dumps(USERNAME)})"
        root_key = "user"
        print(
            f"Token ({token_source}) is not a user PAT for {USERNAME}; "
            "falling back to public stats."
        )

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
          totalPullRequestContributions
          totalIssueContributions
          totalPullRequestReviewContributions
          totalRepositoryContributions
          contributionCalendar {{ totalContributions }}
          commitContributionsByRepository(maxRepositories: 100) {{
            repository {{ nameWithOwner isPrivate isFork stargazerCount }}
            contributions {{ totalCount }}
          }}
          pullRequestContributionsByRepository(maxRepositories: 100) {{
            repository {{ nameWithOwner isPrivate isFork stargazerCount }}
            contributions {{ totalCount }}
          }}
          issueContributionsByRepository(maxRepositories: 100) {{
            repository {{ nameWithOwner isPrivate isFork stargazerCount }}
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

    # Extra collaborator/org repos (captures private repos not yet in repositoriesContributedTo)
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

    # Deduplicate all discovered repos for default-branch commit scan
    all_repos_map = {}
    for repo in owned_repos + contrib_repos + extra_repos:
        if repo and repo.get("nameWithOwner"):
            all_repos_map[repo["nameWithOwner"]] = repo

    # Only scan repos that help us compute private active counts & contributed public commits
    commit_scan_counts = scan_default_branch_commits(
        list(all_repos_map.values()), author_id, since_iso, token
    )

    # Aggregate active repos (public vs private) without exposing private names
    active_public = set()
    active_private = set()
    public_contrib_map = {}

    def ensure_public_entry(repo_obj):
        name = repo_obj["nameWithOwner"]
        owner = name.split("/", 1)[0]
        if owner.lower() == USERNAME.lower():
            return None
        if repo_obj.get("isPrivate"):
            return None
        if name not in public_contrib_map:
            public_contrib_map[name] = {
                "name": name,
                "stars": int(repo_obj.get("stargazerCount") or 0),
                "commits": 0,
                "prs": 0,
                "issues": 0,
            }
        return public_contrib_map[name]

    for item in cc.get("commitContributionsByRepository") or []:
        repo_obj = item["repository"]
        name = repo_obj["nameWithOwner"]
        cnt = int(item["contributions"]["totalCount"] or 0)
        if cnt <= 0:
            continue
        if repo_obj.get("isPrivate"):
            active_private.add(name)
        else:
            active_public.add(name)
            entry = ensure_public_entry(repo_obj)
            if entry:
                entry["commits"] = max(entry["commits"], cnt)

    for item in cc.get("pullRequestContributionsByRepository") or []:
        repo_obj = item["repository"]
        name = repo_obj["nameWithOwner"]
        cnt = int(item["contributions"]["totalCount"] or 0)
        if cnt <= 0:
            continue
        if repo_obj.get("isPrivate"):
            active_private.add(name)
        else:
            active_public.add(name)
            entry = ensure_public_entry(repo_obj)
            if entry:
                entry["prs"] = max(entry["prs"], cnt)

    for item in cc.get("issueContributionsByRepository") or []:
        repo_obj = item["repository"]
        name = repo_obj["nameWithOwner"]
        cnt = int(item["contributions"]["totalCount"] or 0)
        if cnt <= 0:
            continue
        if repo_obj.get("isPrivate"):
            active_private.add(name)
        else:
            active_public.add(name)
            entry = ensure_public_entry(repo_obj)
            if entry:
                entry["issues"] = max(entry["issues"], cnt)

    for name, cnt in commit_scan_counts.items():
        repo_obj = all_repos_map.get(name)
        if not repo_obj or cnt <= 0:
            continue
        if repo_obj.get("isPrivate"):
            active_private.add(name)
        else:
            active_public.add(name)
            entry = ensure_public_entry(repo_obj)
            if entry:
                entry["commits"] = max(entry["commits"], cnt)

    # Also ensure featured public repos appear if the user ever contributed to them
    for repo_obj in contrib_repos:
        name = repo_obj.get("nameWithOwner", "")
        if name in FEATURED_PUBLIC_REPOS and not repo_obj.get("isPrivate"):
            ensure_public_entry(repo_obj)

    def contrib_sort_key(item):
        is_featured = 1 if item["name"] in FEATURED_PUBLIC_REPOS else 0
        has_code = 1 if (item["commits"] > 0 or item["prs"] > 0) else 0
        activity = item["commits"] + item["prs"] * 4 + item["issues"]
        visibility = math.log10(item["stars"] + 1)
        return (is_featured, has_code, round(activity + visibility * 3.0, 2), item["stars"])

    featured_contribs = sorted(
        public_contrib_map.values(),
        key=contrib_sort_key,
        reverse=True,
    )[:MAX_CONTRIB_ITEMS]

    owned_public_stars = sum(
        int(r.get("stargazerCount") or 0) for r in owned_repos if not r.get("isPrivate")
    )
    owned_private_stars = sum(
        int(r.get("stargazerCount") or 0) for r in owned_repos if r.get("isPrivate")
    )
    owned_stars = owned_public_stars + owned_private_stars

    public_commits = int(cc.get("totalCommitContributions") or 0)
    private_commits = int(cc.get("restrictedContributionsCount") or 0)
    total_commits = public_commits + private_commits
    total_prs = int(summary["pullRequests"]["totalCount"] or 0)
    total_issues = int(summary["issues"]["totalCount"] or 0)
    total_reviews = int(cc.get("totalPullRequestReviewContributions") or 0)
    total_contributions = int(cc["contributionCalendar"]["totalContributions"] or 0)
    followers = int(summary["followers"]["totalCount"] or 0)

    contributed_total = len(active_public) + len(active_private)

    rank_level, rank_percentile = calculate_rank(
        commits=total_commits,
        prs=total_prs,
        issues=total_issues,
        reviews=total_reviews,
        stars=owned_stars,
        followers=followers,
    )

    return {
        "display_name": display_name,
        "username": summary["login"],
        "has_private_access": has_private_access,
        "updated_at": now.strftime("%Y-%m-%d"),
        "owned_stars": owned_stars,
        "owned_private_stars": owned_private_stars,
        "commits_1y": total_commits,
        "commits_public_1y": public_commits,
        "commits_private_1y": private_commits,
        "prs_total": total_prs,
        "issues_total": total_issues,
        "reviews_1y": total_reviews,
        "contributions_1y": total_contributions,
        "active_public_repos": len(active_public),
        "active_private_repos": len(active_private),
        "contributed_total": contributed_total,
        "featured_contribs": featured_contribs,
        "rank_level": rank_level,
        "rank_percentile": rank_percentile,
    }


def exponential_cdf(x):
    return 1.0 - 2.0 ** (-x)


def log_normal_cdf(x):
    return x / (1.0 + x)


def calculate_rank(commits, prs, issues, reviews, stars, followers):
    """Same weighted CDF rank formula used by github-readme-stats."""
    weighted = (
        2 * exponential_cdf(commits / 250)
        + 3 * exponential_cdf(prs / 50)
        + 1 * exponential_cdf(issues / 25)
        + 1 * exponential_cdf(reviews / 2)
        + 4 * log_normal_cdf(stars / 50)
        + 1 * log_normal_cdf(followers / 10)
    ) / 12.0
    rank = (1.0 - weighted) * 100.0
    thresholds = [
        (1, "S"),
        (12.5, "A+"),
        (25, "A"),
        (37.5, "A-"),
        (50, "B+"),
        (62.5, "B"),
        (75, "B-"),
        (87.5, "C+"),
        (100, "C"),
    ]
    for limit, level in thresholds:
        if rank <= limit:
            return level, rank
    return "C", rank


def format_num(value):
    return f"{int(value):,}"


def format_compact(value):
    value = int(value or 0)
    if value >= 1000:
        return f"{value / 1000:.1f}k"
    return str(value)


def truncate(text, max_len=24):
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def build_contrib_meta(item):
    parts = []
    if item["commits"] > 0:
        suffix = "commit" if item["commits"] == 1 else "commits"
        parts.append(f"{item['commits']} {suffix}")
    if item["prs"] > 0:
        suffix = "PR" if item["prs"] == 1 else "PRs"
        parts.append(f"{item['prs']} {suffix}")
    if item["issues"] > 0 and not parts:
        suffix = "issue" if item["issues"] == 1 else "issues"
        parts.append(f"{item['issues']} {suffix}")
    return " · ".join(parts) if parts else "contributor"


def render_svg(stats, theme_name):
    t = THEMES[theme_name]
    width = 800
    height = 282

    title = f"{stats['display_name']}'s GitHub Stats"
    if stats["has_private_access"]:
        badge_text = "Public + Private"
        badge_bg = t["green_bg"]
        badge_border = t["green_border"]
        badge_fg = t["green"]
        badge_w = 104
    else:
        badge_text = "Public Only"
        badge_bg = t["chip_bg"]
        badge_border = t["chip_border"]
        badge_fg = t["muted"]
        badge_w = 82

    # Ring progress
    radius = 40
    circumference = 2 * math.pi * radius
    progress = max(0.05, min(1.0, (100.0 - stats["rank_percentile"]) / 100.0))
    dash_offset = circumference * (1.0 - progress)

    metric_rows = [
        ("star", "Owned Stars", format_num(stats["owned_stars"])),
        ("commit", "Commits (last year)", format_num(stats["commits_1y"])),
        ("pr", "Total PRs", format_num(stats["prs_total"])),
        ("issue", "Total Issues", format_num(stats["issues_total"])),
        ("review", "PR Reviews (last year)", format_num(stats["reviews_1y"])),
        ("repo", "Active Repos (last year)", format_num(stats["contributed_total"])),
    ]

    rows_svg = []
    for idx, (icon_key, label, value) in enumerate(metric_rows):
        y = 78 + idx * 27
        rows_svg.append(
            f'<g transform="translate(24, {y})">'
            f'<svg width="14" height="14" viewBox="0 0 16 16" y="-11" fill="{t["icon"]}">'
            f'<path d="{ICONS[icon_key]}"/></svg>'
            f'<text x="23" y="0" fill="{t["label"]}" font-family="Segoe UI, Helvetica, Arial, sans-serif" '
            f'font-size="13" font-weight="600">{escape(label)}</text>'
            f'<text x="252" y="0" text-anchor="end" fill="{t["text"]}" '
            f'font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="13" font-weight="700">{escape(value)}</text>'
            f"</g>"
        )

    # Right column: featured public contributions
    contrib_svg = []
    for idx, item in enumerate(stats["featured_contribs"]):
        y = 84 + idx * 31
        repo_name = truncate(item["name"], 27)
        meta = build_contrib_meta(item)
        star_text = format_compact(item["stars"])
        contrib_svg.append(
            f'<g transform="translate(442, {y})">'
            f'<rect x="0" y="-13" width="334" height="26" rx="6" fill="{t["row_bg"]}" stroke="{t["row_border"]}"/>'
            f'<text x="10" y="4" fill="{t["accent"]}" font-family="Segoe UI, Helvetica, Arial, sans-serif" '
            f'font-size="11.5" font-weight="600">{escape(repo_name)}</text>'
            f'<text x="324" y="4" text-anchor="end" fill="{t["muted"]}" '
            f'font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="10.5">'
            f'<tspan fill="{t["gold"]}">★</tspan> {escape(star_text)} · {escape(meta)}</text>'
            f"</g>"
        )

    if stats["has_private_access"]:
        repo_breakdown = (
            f"{stats['active_public_repos']} public + {stats['active_private_repos']} private active repos"
        )
        footer_left = (
            f"Contributions (1y): {format_num(stats['contributions_1y'])} · "
            f"Commits: {format_num(stats['commits_public_1y'])} pub / {format_num(stats['commits_private_1y'])} priv"
        )
    else:
        repo_breakdown = f"{stats['active_public_repos']} public active repos"
        footer_left = (
            f"Contributions (1y): {format_num(stats['contributions_1y'])} · "
            "Add GH_STATS_TOKEN secret for private repos"
        )

    footer_right = f"Updated {stats['updated_at']} UTC"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">{escape(title)}</title>
  <desc id="desc">Self-hosted GitHub statistics card including private activity and public contributions.</desc>
  <defs>
    <filter id="shadow" x="-5%" y="-10%" width="110%" height="125%">
      <feDropShadow dx="0" dy="6" stdDeviation="6" flood-color="{t["shadow"]}" flood-opacity="0.10"/>
    </filter>
  </defs>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="10" fill="{t["bg"]}" stroke="{t["border"]}" filter="url(#shadow)"/>

  <!-- Header -->
  <text x="24" y="34" fill="{t["title"]}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="18" font-weight="700">{escape(title)}</text>
  <rect x="{width - 24 - badge_w}" y="17" width="{badge_w}" height="22" rx="11" fill="{badge_bg}" stroke="{badge_border}"/>
  <text x="{width - 24 - badge_w / 2:.1f}" y="32" text-anchor="middle" fill="{badge_fg}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="11" font-weight="600">{escape(badge_text)}</text>
  <line x1="24" y1="49" x2="{width - 24}" y2="49" stroke="{t["divider"]}" stroke-width="1"/>

  <!-- Left: Stats -->
  {''.join(rows_svg)}

  <!-- Center: Rank Ring -->
  <g transform="translate(352, 140)">
    <circle cx="0" cy="0" r="{radius}" fill="none" stroke="{t["ring_bg"]}" stroke-width="6"/>
    <circle cx="0" cy="0" r="{radius}" fill="none" stroke="{t["ring_fg"]}" stroke-width="6"
            stroke-linecap="round"
            stroke-dasharray="{circumference:.2f}"
            stroke-dashoffset="{dash_offset:.2f}"
            transform="rotate(-90)"/>
    <text x="0" y="7" text-anchor="middle" fill="{t["text"]}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="22" font-weight="700">{escape(stats["rank_level"])}</text>
    <text x="0" y="59" text-anchor="middle" fill="{t["muted"]}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="10.5">Top {stats["rank_percentile"]:.1f}%</text>
  </g>

  <!-- Vertical Divider -->
  <line x1="422" y1="62" x2="422" y2="234" stroke="{t["divider"]}" stroke-width="1"/>

  <!-- Right: Public Contributions -->
  <text x="442" y="65" fill="{t["text"]}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="12" font-weight="700">Public Contributions (1y)</text>
  {''.join(contrib_svg)}
  <text x="442" y="236" fill="{t["muted"]}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="10.5">{escape(repo_breakdown)}</text>

  <!-- Footer -->
  <line x1="24" y1="248" x2="{width - 24}" y2="248" stroke="{t["divider"]}" stroke-width="1"/>
  <text x="24" y="267" fill="{t["muted"]}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="11">{escape(footer_left)}</text>
  <text x="{width - 24}" y="267" text-anchor="end" fill="{t["muted"]}" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="11">{escape(footer_right)}</text>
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
        f"Summary: stars={stats['owned_stars']}, commits_1y={stats['commits_1y']} "
        f"(pub={stats['commits_public_1y']}, priv={stats['commits_private_1y']}), "
        f"prs={stats['prs_total']}, issues={stats['issues_total']}, "
        f"reviews_1y={stats['reviews_1y']}, active_repos={stats['contributed_total']} "
        f"(pub={stats['active_public_repos']}, priv={stats['active_private_repos']}), "
        f"rank={stats['rank_level']} ({stats['rank_percentile']:.1f}%)"
    )


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as exc:
        print(f"GitHub API error: {exc.code} {exc.reason}", file=sys.stderr)
        print(exc.read().decode("utf-8", errors="replace"), file=sys.stderr)
        raise
