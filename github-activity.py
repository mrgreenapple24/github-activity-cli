#!/usr/bin/env python3
"""
github-activity: CLI tool to fetch and display recent GitHub user activity.

Usage:
    python github-activity.py <username>
    python github-activity.py <username> --type <event_type>
    python github-activity.py <username> --limit <number>
"""

import json
import sys
import urllib.error
import urllib.request

# ── ANSI colour helpers ──────────────────────────────────────────────────────

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
CYAN = "\033[36m"
RED = "\033[31m"
BLUE = "\033[34m"
MAGENTA = "\033[35m"


def c(text, *codes):
    return "".join(codes) + str(text) + RESET


# ── GitHub API ───────────────────────────────────────────────────────────────

API_BASE = "https://api.github.com"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "github-activity-cli/1.0",
}


def fetch_events(username):
    url = f"{API_BASE}/users/{username}/events/public?per_page=100"
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(c(f"\n  ✗ User '{username}' not found on GitHub.", RED, BOLD))
        elif e.code == 403:
            try:
                body = json.loads(e.read().decode())
                msg = body.get("message", "Forbidden")
            except Exception:
                msg = "Forbidden (rate-limited or blocked)"
            print(c(f"\n  ✗ API error 403: {msg}", RED, BOLD))
        else:
            print(c(f"\n  ✗ HTTP error {e.code}: {e.reason}", RED, BOLD))
        sys.exit(1)
    except urllib.error.URLError as e:
        print(c(f"\n  ✗ Network error: {e.reason}", RED, BOLD))
        sys.exit(1)


# ── Event formatters ─────────────────────────────────────────────────────────


def fmt_push(e):
    payload = e["payload"]
    repo = e["repo"]["name"]
    commits = payload.get("commits", [])
    n = payload.get("size", len(commits))
    noun = "commit" if n == 1 else "commits"
    lines = [f"{c('↑', GREEN, BOLD)} Pushed {c(n, BOLD)} {noun} to {c(repo, CYAN)}"]
    for commit in commits[:3]:
        sha = commit["sha"][:7]
        msg = commit["message"].splitlines()[0][:72]
        lines.append(f"    {c(sha, DIM)}  {msg}")
    if n > 3:
        lines.append(f"    {c(f'… and {n - 3} more', DIM)}")
    return lines


def fmt_create(e):
    payload = e["payload"]
    repo = e["repo"]["name"]
    ref_type = payload.get("ref_type", "")
    ref = payload.get("ref") or ""
    if ref_type == "repository":
        return [f"{c('✚', GREEN, BOLD)} Created repository {c(repo, CYAN)}"]
    elif ref_type == "branch":
        return [
            f"{c('⎇', YELLOW, BOLD)} Created branch {c(ref, YELLOW)} in {c(repo, CYAN)}"
        ]
    elif ref_type == "tag":
        return [
            f"{c('⚑', MAGENTA, BOLD)} Created tag {c(ref, MAGENTA)} in {c(repo, CYAN)}"
        ]
    return [f"{c('✚', GREEN, BOLD)} Created {ref_type} in {c(repo, CYAN)}"]


def fmt_delete(e):
    payload = e["payload"]
    repo = e["repo"]["name"]
    ref_type = payload.get("ref_type", "")
    ref = payload.get("ref") or ""
    return [f"{c('✖', RED, BOLD)} Deleted {ref_type} {c(ref, DIM)} in {c(repo, CYAN)}"]


def fmt_issues(e):
    payload = e["payload"]
    action = payload.get("action", "")
    issue = payload.get("issue", {})
    repo = e["repo"]["name"]
    number = issue.get("number", "?")
    title = issue.get("title", "")[:72]
    icons = {
        "opened": c("◉", GREEN, BOLD),
        "closed": c("◎", RED, BOLD),
        "reopened": c("◉", YELLOW, BOLD),
    }
    icon = icons.get(action, c("●", DIM))
    return [
        f"{icon} {action.capitalize()} issue #{number} in {c(repo, CYAN)}",
        f"    {c(title, DIM)}",
    ]


def fmt_pr(e):
    payload = e["payload"]
    action = payload.get("action", "")
    pr = payload.get("pull_request", {})
    repo = e["repo"]["name"]
    number = pr.get("number", "?")
    title = pr.get("title", "")[:72]
    merged = pr.get("merged", False)
    if action == "closed" and merged:
        icon = c("⇒", MAGENTA, BOLD)
        label = "Merged"
    elif action == "opened":
        icon = c("⇒", GREEN, BOLD)
        label = "Opened"
    else:
        icon = c("⇒", YELLOW, BOLD)
        label = action.capitalize()
    return [f"{icon} {label} PR #{number} in {c(repo, CYAN)}", f"    {c(title, DIM)}"]


def fmt_watch(e):
    repo = e["repo"]["name"]
    return [f"{c('★', YELLOW, BOLD)} Starred {c(repo, CYAN)}"]


def fmt_fork(e):
    repo = e["repo"]["name"]
    forkee = e["payload"].get("forkee", {}).get("full_name", "")
    return [f"{c('⑂', BLUE, BOLD)} Forked {c(repo, CYAN)} → {c(forkee, BLUE)}"]


def fmt_comment(label, colour):
    def _fmt(e):
        repo = e["repo"]["name"]
        comment = e["payload"].get("comment", {})
        body = comment.get("body", "")[:80].replace("\n", " ")
        return [
            f"{c('✎', colour, BOLD)} {label} on {c(repo, CYAN)}",
            f"    {c(body, DIM)}",
        ]

    return _fmt


def fmt_release(e):
    repo = e["repo"]["name"]
    release = e["payload"].get("release", {})
    tag = release.get("tag_name", "")
    name = release.get("name", "") or tag
    return [
        f"{c('⬆', MAGENTA, BOLD)} Published release {c(tag, MAGENTA)} ({name}) in {c(repo, CYAN)}"
    ]


def fmt_member(e):
    repo = e["repo"]["name"]
    member = e["payload"].get("member", {}).get("login", "?")
    action = e["payload"].get("action", "added")
    return [
        f"{c('+', CYAN, BOLD)} {action.capitalize()} {c(member, BOLD)} as collaborator in {c(repo, CYAN)}"
    ]


def fmt_public(e):
    repo = e["repo"]["name"]
    return [f"{c('*', GREEN, BOLD)} Made {c(repo, CYAN)} public"]


def fmt_gollum(e):
    repo = e["repo"]["name"]
    pages = e["payload"].get("pages", [])
    n = len(pages)
    return [f"{c('#', BLUE, BOLD)} Updated {n} wiki page(s) in {c(repo, CYAN)}"]


def fmt_unknown(e):
    return [f"{c('.', DIM)} {e['type']} in {c(e['repo']['name'], CYAN)}"]


EVENT_FORMATTERS = {
    "PushEvent": fmt_push,
    "CreateEvent": fmt_create,
    "DeleteEvent": fmt_delete,
    "IssuesEvent": fmt_issues,
    "PullRequestEvent": fmt_pr,
    "WatchEvent": fmt_watch,
    "ForkEvent": fmt_fork,
    "IssueCommentEvent": fmt_comment("Commented on issue", CYAN),
    "PullRequestReviewEvent": fmt_comment("Reviewed PR", BLUE),
    "PullRequestReviewCommentEvent": fmt_comment("Commented on PR", BLUE),
    "CommitCommentEvent": fmt_comment("Commented on commit", DIM),
    "ReleaseEvent": fmt_release,
    "MemberEvent": fmt_member,
    "PublicEvent": fmt_public,
    "GollumEvent": fmt_gollum,
}

KNOWN_TYPES = sorted(EVENT_FORMATTERS.keys())


# ── Argument parsing (stdlib only) ───────────────────────────────────────────


def parse_args(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)

    username = None
    limit = 30
    type_filter = None
    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg in ("--limit", "-n"):
            i += 1
            try:
                limit = int(argv[i])
            except (IndexError, ValueError):
                print(c("  ✗ --limit requires an integer.", RED))
                sys.exit(1)
        elif arg in ("--type", "-t"):
            i += 1
            if i >= len(argv):
                print(c("  ✗ --type requires an event type.", RED))
                sys.exit(1)
            type_filter = argv[i]
        elif arg.startswith("-"):
            print(c(f"  ✗ Unknown option: {arg}", RED))
            sys.exit(1)
        else:
            username = arg
        i += 1

    if not username:
        print(c("  ✗ Please provide a GitHub username.", RED))
        print(
            "  Usage: python github-activity.py <username> [--limit N] [--type EventType]"
        )
        sys.exit(1)

    return {"username": username, "limit": limit, "type_filter": type_filter}


# ── Display ──────────────────────────────────────────────────────────────────


def display_events(events, limit, type_filter):
    if type_filter:
        normalised = (
            type_filter
            if type_filter.endswith("Event")
            else type_filter.capitalize() + "Event"
        )
        events = [e for e in events if e["type"] == normalised]
        if not events:
            print(c(f"\n  No '{normalised}' events found.", YELLOW))
            print(c(f"  Known types: {', '.join(KNOWN_TYPES)}", DIM))
            return

    events = events[:limit]
    if not events:
        print(c("\n  No recent public activity found.", YELLOW))
        return

    print()
    for e in events:
        fmt = EVENT_FORMATTERS.get(e["type"], fmt_unknown)
        try:
            lines = fmt(e)
        except Exception:
            lines = fmt_unknown(e)
        created = e.get("created_at", "")[:10]
        prefix = c(f"  {created}  ", DIM)
        for idx, line in enumerate(lines):
            if idx == 0:
                print(prefix + line)
            else:
                print(" " * 14 + line)
    print()


# ── Entry point ──────────────────────────────────────────────────────────────


def main():
    args = parse_args(sys.argv)
    username = args["username"]
    limit = args["limit"]
    tf = args["type_filter"]

    print(
        c(f"\n  Fetching activity for ", DIM) + c(username, BOLD, CYAN) + c(" …", DIM)
    )

    events = fetch_events(username)

    header = f"  Recent GitHub Activity — {username}"
    print(c("─" * len(header), DIM))
    print(c(header, BOLD))
    print(c("─" * len(header), DIM))

    if tf:
        print(c(f"  Filter: {tf}", DIM))

    display_events(events, limit, tf)


if __name__ == "__main__":
    main()
