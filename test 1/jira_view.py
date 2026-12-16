"""Shows JIRA issues the way /fetch, /fetchstaging, /fetchbacklog and /search display them, as Markdown to relay in chat.

Run from "test 1":
    python jira_view.py show KEY [KEY ...] [--cache]
        One issue each, /fetch's format: linked key and summary, the condensed line
        (type | internal status | assignee | epic | components, empty parts left out), the description
        and comments converted to Markdown (comments newest first) and the attachment names.
    python jira_view.py list --jql "<JQL>" [--product NAME | --exclude-product NAME] [--since-state FILE] [--cache] [--max N]
        The same format for every match, in the canonical status order (JQL order within a status).
        --product / --exclude-product add that product's components from products.py (e.g. "ALP IL").
        --since-state reads "last_run" from FILE, adds created >= it to the JQL, and saves the current
        time there after a successful search, even with no matches (/fetchbacklog).
    python jira_view.py search [--text WORDS] [--assignee USERNAME] [--status STATUS] [--open-sprints]
                               [--jql CLAUSE] [--project KEY] [--max N]
        /search's grouped table: by internal status (canonical order), then by epic (alias name when
        there is one, "—" last), rows Key | Issue Type | Summary | Assignee, Story, Bug and Spike first.
        --status takes the internal name ("on staging") or the JIRA name ("In Test").
--cache downloads attachments with attachment_helper.py and prints one line per file at the very end,
    CACHED<TAB><KEY> attachment: <filename><TAB><file:/// URI>
which are for registering the files as references, not for showing in chat.

Read-only against JIRA. STATUS_MAP must match the table in CLAUDE.md; a test checks that.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from epic_aliases import EPIC_ALIASES
from jira_markup import to_markdown

# The JIRA status → internal status table from CLAUDE.md, in its row order (the canonical display order).
STATUS_MAP = {
    "To Do": "to do",
    "New": "blocked",
    "In Progress": "in progress",
    "In Review": "code review",
    "To Refine": "on dev",
    "In Test": "on staging",
    "Verify": "test failed",
    "Done": "approved",
}
TYPE_ORDER = ["Story", "Bug", "Spike"]
STATE_TIME_FORMAT = "%Y/%m/%d %H:%M"
NO_EPIC = "—"


class ViewError(Exception):
    pass


# JIRA access: jira_client connects when imported, so it is imported only when JIRA is actually needed.
def _jira_client():
    import jira_client
    return jira_client


def fetch_issue(key: str):
    return _jira_client().get_issue(key)


def run_search(jql: str, max_results: int):
    return _jira_client().search_issues(jql, max_results=max_results)


def issue_url(key: str) -> str:
    return _jira_client().issue_url(key)


def cache_files(issue) -> list:
    from attachment_helper import cache_attachments
    return cache_attachments(issue)


# ---------- formatting ----------

def internal_status(jira_status: str) -> str:
    return STATUS_MAP.get(jira_status, f"{jira_status} (unmapped)")


def status_rank(jira_status: str) -> int:
    order = list(STATUS_MAP)
    return order.index(jira_status) if jira_status in STATUS_MAP else len(order)


def condensed_line(issue) -> str:
    f = issue.fields
    parts = [
        f.issuetype.name,
        internal_status(f.status.name),
        f.assignee.displayName if f.assignee else None,
        getattr(f, "customfield_10006", None),
        ", ".join(c.name for c in (f.components or [])) or None,
    ]
    return " | ".join(p for p in parts if p)


def comments_newest_first(issue) -> list:
    comment = getattr(issue.fields, "comment", None)
    return sorted(getattr(comment, "comments", None) or [], key=lambda c: c.created, reverse=True)


def attachment_names(issue) -> list:
    return [a.filename for a in (getattr(issue.fields, "attachment", None) or [])]


def render_issue(issue, url: str) -> str:
    f = issue.fields
    out = [f"**[{issue.key}]({url})** — {f.summary}", "", condensed_line(issue)]
    if f.description:
        out += ["", "**Description**", "", to_markdown(f.description)]
    comments = comments_newest_first(issue)
    if comments:
        out += ["", "**Comments**"]
        for c in comments:
            out += ["", f"**{c.author.displayName}**", "", to_markdown(c.body)]
    names = attachment_names(issue)
    if names:
        out += ["", "**Attachments**", ""] + [f"- {n}" for n in names]
    return "\n".join(out)


def cached_lines(issue) -> list:
    return [f"CACHED\t{issue.key} attachment: {c['filename']}\t{Path(c['path']).resolve().as_uri()}"
            for c in cache_files(issue)]


def by_status(issues) -> list:
    """Canonical status order; the JQL order is kept within a status (sorted() is stable)."""
    return sorted(issues, key=lambda i: status_rank(i.fields.status.name))


# ---------- show / list ----------

def show(keys, cache=False) -> str:
    issues = [fetch_issue(_full_key(k)) for k in keys]
    return _render_many(issues, cache)


def _full_key(key: str) -> str:
    """Bare digits get DEFAULT_PROJECT from jira_client, as /fetch does (e.g. 3008 → TRSC-3008)."""
    key = key.strip().upper()
    return f"{_jira_client().DEFAULT_PROJECT}-{key}" if key.isdigit() else key


def _render_many(issues, cache: bool) -> str:
    blocks = [render_issue(i, issue_url(i.key)) for i in issues]
    text = "\n\n---\n\n".join(blocks)
    if cache:
        lines = [line for i in issues for line in cached_lines(i)]
        if lines:
            text += "\n\n" + "\n".join(lines)
    return text


def with_clause(jql: str, clause: str | None) -> str:
    """ANDs a clause into the JQL, before any ORDER BY."""
    if not clause:
        return jql
    m = re.search(r"\s+ORDER\s+BY\s", jql, re.IGNORECASE)
    head, tail = (jql[:m.start()], jql[m.start():]) if m else (jql, "")
    return f"{head} AND {clause}{tail}"


def with_since(jql: str, since: str | None) -> str:
    """Adds created >= since before any ORDER BY."""
    return with_clause(jql, f'created >= "{since}"' if since else None)


def with_product(jql: str, product: str | None = None, exclude_product: str | None = None) -> str:
    """Scopes the JQL to a product's components, or leaves them out, via products.py (never retyped names)."""
    from products import component_clause
    if product:
        jql = with_clause(jql, component_clause(product))
    if exclude_product:
        jql = with_clause(jql, component_clause(exclude_product, exclude=True))
    return jql


def read_state(path: Path) -> str | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get("last_run")


def write_state(path: Path, now: datetime) -> None:
    path.write_text(json.dumps({"last_run": now.strftime(STATE_TIME_FORMAT)}), encoding="utf-8")


def list_issues(jql: str, since_state: str | None = None, cache=False, max_results=200, now=None,
                product: str | None = None, exclude_product: str | None = None) -> str:
    jql = with_product(jql, product, exclude_product)
    state = Path(since_state) if since_state else None
    if state:
        jql = with_since(jql, read_state(state))
    issues = list(run_search(jql, max_results))
    if state:
        write_state(state, now or datetime.now())
    if not issues:
        return "No issues match."
    header = f"{len(issues)} issue{'s' if len(issues) != 1 else ''}"
    return header + "\n\n" + _render_many(by_status(issues), cache)


# ---------- search ----------

def resolve_status(value: str) -> str:
    """Internal name or JIRA name (any case) → JIRA status name."""
    wanted = value.strip().strip('"').casefold()
    for jira_name, internal in STATUS_MAP.items():
        if wanted in (jira_name.casefold(), internal.casefold()):
            return jira_name
    raise ViewError(f'Unknown status "{value}": it is not in the status table in CLAUDE.md, so ask the user what it maps to.')


def search_jql(text=None, assignee=None, status=None, open_sprints=False, extra=None, project="TRSC") -> str:
    clauses = [f"project = {project}"]
    if text:
        clauses.append(f'text ~ "{text}"')
    if assignee:
        clauses.append(f'assignee = "{assignee}"')
    if status:
        clauses.append(f'status = "{resolve_status(status)}"')
    if open_sprints:
        clauses.append("sprint in openSprints()")
    if extra:
        clauses.append(f"({extra})")
    return " AND ".join(clauses)


def _key_number(key: str):
    project, _, number = key.partition("-")
    return (project, int(number) if number.isdigit() else 0)


def _type_rank(name: str):
    return (TYPE_ORDER.index(name), "") if name in TYPE_ORDER else (len(TYPE_ORDER), name.casefold())


def epic_label(epic_key) -> str:
    if not epic_key:
        return NO_EPIC
    for name, key in EPIC_ALIASES.items():
        if key == epic_key:
            return name
    return epic_key


def _cell(text) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ")


def render_search(issues) -> str:
    groups = {}
    for i in issues:
        groups.setdefault(i.fields.status.name, []).append(i)
    out = []
    for status in sorted(groups, key=lambda s: (status_rank(s), s)):
        out += [f'**"{internal_status(status)}"**', ""]
        epics = {}
        for i in groups[status]:
            epics.setdefault(getattr(i.fields, "customfield_10006", None), []).append(i)
        for epic in sorted(epics, key=lambda e: (e is None, _key_number(e) if e else ("", 0))):
            out += [f"*{epic_label(epic)}*", "", "| Key | Issue Type | Summary | Assignee |", "|---|---|---|---|"]
            rows = sorted(epics[epic], key=lambda i: (_type_rank(i.fields.issuetype.name), _key_number(i.key)))
            for i in rows:
                f = i.fields
                assignee = f.assignee.displayName if f.assignee else "Unassigned"
                out.append(f"| [{i.key}]({issue_url(i.key)}) | {_cell(f.issuetype.name)} | {_cell(f.summary)} | {_cell(assignee)} |")
            out.append("")
    return "\n".join(out).rstrip()


def search(text=None, assignee=None, status=None, open_sprints=False, extra=None, project="TRSC", max_results=200) -> str:
    jql = search_jql(text, assignee, status, open_sprints, extra, project)
    issues = list(run_search(jql, max_results))
    if not issues:
        return f"JQL: {jql}\n\nNo issues match."
    return f"JQL: {jql}\n\n{len(issues)} match{'es' if len(issues) != 1 else ''}\n\n" + render_search(issues)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass  # captured or already-used streams cannot change encoding
    p = argparse.ArgumentParser(description="Show JIRA issues as /fetch, /fetchstaging, /fetchbacklog and /search display them.")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("show")
    s.add_argument("keys", nargs="+")
    s.add_argument("--cache", action="store_true")
    l = sub.add_parser("list")
    l.add_argument("--jql", required=True)
    l.add_argument("--since-state", metavar="FILE")
    l.add_argument("--product", metavar="NAME", help="only this product's components (products.py)")
    l.add_argument("--exclude-product", metavar="NAME", help="leave this product's components out (products.py)")
    l.add_argument("--cache", action="store_true")
    l.add_argument("--max", type=int, default=200)
    q = sub.add_parser("search")
    q.add_argument("--text")
    q.add_argument("--assignee", metavar="USERNAME")
    q.add_argument("--status")
    q.add_argument("--open-sprints", action="store_true")
    q.add_argument("--jql", metavar="CLAUSE", help="an extra JQL clause, ANDed with the others")
    q.add_argument("--project", default="TRSC")
    q.add_argument("--max", type=int, default=200)
    a = p.parse_args(argv)
    try:
        if a.command == "show":
            print(show(a.keys, a.cache))
        elif a.command == "list":
            print(list_issues(a.jql, a.since_state, a.cache, a.max, product=a.product, exclude_product=a.exclude_product))
        else:
            print(search(a.text, a.assignee, a.status, a.open_sprints, a.jql, a.project, a.max))
    except ViewError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
