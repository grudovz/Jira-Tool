---
name: search
description: 'Search for JIRA issues by keyword, assignee, status, and/or sprint, and display matches grouped by status. Use when the user asks to "fetch"/"list"/"show" multiple issues (e.g. "issues in the current sprint that are on staging", "bugs assigned to X"), or types /search — as opposed to a single known issue key, which is /fetch.'
argument-hint: '[keyword] [assignee] [status] [sprint]'
---

# Search JIRA Issues

## When to Use
- The user wants a list of issues matching some criteria (keyword, assignee, status, sprint), not a single known issue key — for a specific key, use `/fetch` instead
- Phrases like "fetch issues with status X", "show bugs assigned to Y", "list stories in the current sprint that are on staging", or `/search`

## Procedure
1. **Parse the filter criteria** present in the request — any combination of:
   - **Keyword** — free text to match against summary/description
   - **Assignee** — a name
   - **Status** — a status word/phrase
   - **Sprint scope** — e.g. "current sprint" / "active sprint"
   All are optional; use only the ones actually given.
2. **Resolve assignee** (if given) to a JIRA user, the same way `/comment` resolves `@name` mentions: check the [Team members](../../../.github/team-members.md) table (`.github/team-members.md`, gitignored) first, and only search for names not listed there:
   ```python
   jira.search_users(user="<name>", includeInactive=False)
   ```
   Exactly one match → use that user's `.name` (the JIRA username). Zero or multiple matches → don't guess, ask which user was meant.
3. **Status** (if given) is passed as the user said it: the helper maps an internal name ("on staging") to the JIRA name ("In Test") with the table in [CLAUDE.md](../../../CLAUDE.md), and stops with an error for a status that isn't in the table: then ask, don't guess a mapping.
4. **Search** with [jira_view.py](../../../test%201/jira_view.py), passing only the criteria given, and relay its Markdown in chat as is:
   ```
   python jira_view.py search --text "<keyword>" --assignee <username> --status "<status>" --open-sprints
   ```
   It always scopes to `project = TRSC` (`--project` for another), combines the criteria with `AND` (`text ~ "<keyword>"`, `assignee = "<username>"`, `status = "<JIRA status>"`, `sprint in openSprints()`; `--jql "<clause>"` adds any other clause), and prints the JQL it used. Zero matches print "No issues match.": say so plainly, not as an error.
5. **What it prints** (the display rules; change [jira_view.py](../../../test%201/jira_view.py) and its tests together with them) — results grouped by status, not as one flat list:
   - **Status heading** — the internal status name in quotes, e.g. `"in progress"` (raw JIRA name with "(unmapped)" if it isn't in the table), in the row order of the mapping table in [CLAUDE.md](../../../CLAUDE.md), not JQL/JIRA return order; an unmapped status sorts after every mapped one. Statuses with no matches don't appear.
   - **Feature sub-heading** — under each status, rows grouped by `customfield_10006` (Feature/Epic Link): the alias name from [epic_aliases.py](../../../test%201/epic_aliases.py) when the epic has one, otherwise the raw epic key; no epic link → "—". Sub-headings ascending by epic key, "—" last.
   - **Rows** — **Key** (linked with `issue_url`), **Issue Type**, **Summary**, **Assignee** (or "Unassigned"). Status and Feature/Epic Link are left out of the row, since they're headings.
   - **Row order** — by issue type (**Story**, then **Bug**, then **Spike**, then any other type alphabetically), then by issue key in ticket number order.
   - No description/comments/other detail here — that's what `/fetch` is for on a specific key from the list

## Notes
- Read-only — only ever calls `search_issues` (and `search_users` for assignee resolution); never updates, comments on, or transitions any issue.
- The intended flow is `/search` to find candidates, then `/fetch` on specific keys.
