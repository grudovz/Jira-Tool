---
name: fetchbacklog
description: 'Fetch every TRSC backlog item (sprint is EMPTY, or in the ALP IL backlog sprint, and not Done) created since the last time this skill was run, excluding items you reported yourself, and display each in full /fetch-style detail (condensed metadata line, description, comments, attachments). No ALP IL exclusion. Tracks "last run" via a local timestamp file, auto-updated after each run. Use when the user asks what is new in the backlog since last check, or types /fetchbacklog or says "fetch backlog".'
---

# Fetch New Backlog Items (Since Last Run)

## When to Use
- The user wants to see backlog items that are new since the last time this skill was invoked — e.g. items external colleagues have added to the backlog that may need adjustment
- Phrases like "fetch backlog", "what's new in the backlog", "any new backlog items", or `/fetchbacklog`
- Not a single known key (`/fetch`), not the active-sprint staging list (`/fetchstaging`), not a generic filtered search (`/search`)

## State file
`test 1/fetchbacklog_state.json` — holds the timestamp of the last successful run:
```json
{"last_run": "2026/09/23 14:30"}
```
- Missing file (first-ever run) → treat as "no prior run": fetch the entire current backlog, no time filter.
- After a successful fetch (even zero matches), overwrite this file with the current time, so the next run starts from here.

`jira_view.py`'s `--since-state` does both: it adds `created >= "<last_run>"` to the JQL when the file exists, and saves the current time after the search.

## Procedure
1. **List the new items** with [jira_view.py](../../../test%201/jira_view.py), and relay its Markdown in chat as is, apart from the `CACHED` lines at the end:
   ```
   python jira_view.py list --jql "project = TRSC AND (sprint is EMPTY OR sprint = 73312) AND statusCategory != Done AND reporter != currentUser() ORDER BY created ASC" --since-state fetchbacklog_state.json --cache
   ```
   `sprint = 73312` is the "ALP IL backlog" sprint — ALP IL tickets are filed directly into this standing sprint instead of the empty backlog, so it must be included alongside `sprint is EMPTY` to catch new ALP IL items.
   `reporter != currentUser()` excludes items you reported yourself (whether filed directly in JIRA or via this tool's `/create`) — this digest is for surfacing what colleagues added, not your own items.
   Each issue is printed in `/fetch`'s format (see [What jira_view.py prints](../fetch/SKILL.md#what-jira_viewpy-prints)).
2. **Zero matches** ("No issues match.") → say so plainly (e.g. "No new backlog items since the last check"), not as an error. The state file is still updated.
3. **Register the attachments** from the `CACHED` lines, the same way as `/fetch` step 3.

## Notes
- Read-only against JIRA — it only reads, through `jira_view.py`; never updates, comments on, or transitions any issue. Overwriting the local state file and downloading attachments to the local cache are the only side effects.
- No ALP IL exclusion (unlike `/fetchstaging`/`/releasenotes`): backlog triage covers everything.
