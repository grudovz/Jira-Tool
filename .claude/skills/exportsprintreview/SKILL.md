---
name: exportsprintreview
description: 'Export every TRSC issue moved to status Done within a sprint to a CSV (Key, Summary, Assignee, Component, Issue Type, Epic, Description), for handing off to another agent that builds a sprint review PowerPoint. The window defaults to the active sprint, from its real start time to now; a named sprint or an explicit date range can be given instead. Includes ALP IL by default (same team). Use when the user asks to export sprint review issues, or types /exportsprintreview.'
argument-hint: '[sprint name | <date> to <date>]'
---

# Export Sprint Review Issues

## When to Use
- The user asks to export completed/Done issues for a sprint review presentation, or types `/exportsprintreview`
- Produces a CSV handoff file for a different agent to build a PowerPoint from — this skill never builds the presentation itself
- Not a general completed-issues search (that's `/search`) and not the release-notes fixVersion tagging workflow (`/releasenotes`) — this is read-only and scoped specifically to the recurring sprint-review export

## Window resolution
The window is the sprint's own start and end **timestamps**, not calendar weeks. Sprints here start on a Friday around 11:25 UTC and the sprint review is on the closing Friday, so a Monday-to-Friday window (what this skill used before 2026-12-03) cuts off everything moved to Done on the first Friday after the sprint began (9 issues missed on 26.4-4).
- **Nothing given** → the **active sprint** of project TRSC. Window = its `startDate` to now (the sprint is still open, so no upper bound).
- **A sprint name given** (e.g. `26.4-3`, "previous sprint" = the one before the active sprint) → that sprint. Window = its `startDate` to its `completeDate` (or `endDate` if it has no complete date).
- **An explicit date range given** → interpret dates as day-first (`DD/MM/YY` or `DD/MM/YYYY`, e.g. `13/8/26` → `2026-08-13`), matching `/releasenotes`'s date convention; 2-digit years are `20XX`. Ambiguous date → ask rather than guess. Use `<start> 00:00` to `<end + 1 day> 00:00`.
- Sprint timestamps come from JIRA in UTC; JQL date-times are read in the JIRA user's time zone (`jira.myself()['timeZone']`, currently Europe/Berlin), so the script converts before building the JQL.
- State the sprint name and the exact window used in the report. If the active sprint was only just started (the previous one not yet closed in JIRA can leave the old sprint active), say which sprint was picked so the user can redirect.

## Procedure
1. **Resolve the window and run the JQL** via the existing `search_issues` function in [jira_client.py](../../../test%201/jira_client.py) — do not modify that file. No ALP IL exclusion (unlike `/releasenotes`/`/fetchstaging`) — ALP IL is the same team, and a sprint review should cover all of the team's completed work.

   Run it from the repo's `test 1` folder with the `.venv` Python (use a heredoc or a temp script; it has no backslashes). `SPRINT = None` means the active sprint; set a sprint name for another one. For an explicit date range replace the `sprint_info`/`start`/`end` lines with the two local date-time strings.

   The date clauses are day-inclusive, which a bare date does not give in this JIRA: `after "X"` **excludes the whole of day X** (verified 2026-11-19: TRSC-2145, moved to Done on 11-09 at 14:24, was dropped by `after "2026-11-09"`). That is why sprint windows use exact `YYYY-MM-DD HH:MM` strings, and explicit ranges use `<start> 00:00` and the day after the end.
   ```python
   from datetime import datetime
   from zoneinfo import ZoneInfo
   import re, csv, os
   from jira_client import jira, search_issues
   from jira_markup import to_markdown

   SPRINT = None   # None = the active sprint; or a sprint name such as '26.4-3'

   def sprint_info(name=None):
       jql = 'project = TRSC AND sprint in openSprints()' if name is None else f'project = TRSC AND sprint = "{name}"'
       for i in search_issues(jql, max_results=50):
           for s in (i.fields.customfield_10005 or []):
               d = dict(re.findall(r'(\w+)=([^,\]]*)', s))
               if (name is None and d.get('state') == 'ACTIVE') or d.get('name') == name:
                   return d
       raise SystemExit('SPRINT_NOT_FOUND')

   tz = ZoneInfo(jira.myself()['timeZone'])
   def local(iso):
       return datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(tz).strftime('%Y-%m-%d %H:%M')

   sp = sprint_info(SPRINT)
   start = local(sp['startDate'])
   closed = sp.get('state') == 'CLOSED'
   end = local(sp['completeDate'] if sp.get('completeDate') not in (None, '<null>') else sp['endDate']) if closed else None
   print('SPRINT', sp['name'], sp['state'], '| from', start, '| to', end or 'now (sprint still active)')

   jql = f'project = TRSC AND status changed to "Done" after "{start}"'
   if end:
       jql += f' AND status changed to "Done" before "{end}"'
   jql += ' ORDER BY key ASC'
   issues = search_issues(jql, max_results=200)

   if not issues:
       print('NO_MATCHES')
   else:
       os.makedirs('drafts/sprint review exports', exist_ok=True)
       # file name keeps the date pattern: sprint start date and planned end date
       path = f'drafts/sprint review exports/sprint_review_{start[:10]}_{local(sp["endDate"])[:10]}.csv'
       with open(path, 'w', newline='', encoding='utf-8') as f:
           writer = csv.writer(f)
           writer.writerow(['Key', 'Summary', 'Assignee', 'Component', 'Issue Type', 'Epic', 'Description'])
           for i in issues:
               assignee = i.fields.assignee.displayName if i.fields.assignee else ''
               components = ', '.join(c.name for c in i.fields.components) if i.fields.components else ''
               epic = getattr(i.fields, 'customfield_10006', None) or ''
               description = to_markdown(i.fields.description) if i.fields.description else ''
               writer.writerow([i.key, i.fields.summary, assignee, components, i.fields.issuetype.name, epic, description])
       print(f'WROTE {len(issues)} {path}')
   ```
2. **Zero matches** (`NO_MATCHES`) → report plainly in chat (e.g. "No issues moved to Done in sprint `<name>` since `<start>`"), stop here — don't create a CSV file.
3. **Check the result against the sprint** before reporting: count the sprint's issues in status Done (`project = TRSC AND sprint = <id> AND status = Done`) and compare. A different number means a stray carried-over issue or a window problem; say which.
4. **On success**, report in chat:
   - The sprint name and the exact window used
   - A compact table of what was exported — **Key | Summary | Assignee | Component | Issue Type | Epic** (no Description column — too long for chat; it's in the CSV for the downstream agent)
   - The row count and the output file path (`test 1/drafts/sprint review exports/sprint_review_<start>_<end>.csv`)
   - Anything worth fixing before the handoff: issues with an empty Component, or issues in the sprint that are Rejected or in Verify (they are not moved to Done, so they are not exported; the user may move them first)

## Notes
- Always save the CSV in `test 1/drafts/sprint review exports/` (full path `C:\Users\zgrudov\OneDrive - Amadeus Workplace\Desktop\projects\jira-tool\test 1\drafts\sprint review exports`), never loose in `drafts/` — Cowork picks files up from that folder automatically. Re-running for the same sprint overwrites that sprint's file; delete a superseded file with a different window rather than leaving two overlapping CSVs.
- Read-only against JIRA — only ever calls `search_issues` and reads the user's time zone; never updates, comments on, or transitions any issue. Writing the local CSV file is the only side effect.
- Do not touch `jira_client.py` — only call the existing `search_issues` function. `jira_markup.py` is used read-only via `to_markdown`.
- Output CSV is plain UTF-8, no BOM, written with Python's stdlib `csv` module (there's no reusable CSV-writing helper in this repo — every prior export, including this one, is inline Python matching `/releasenotes`'s and `/fetchbacklog`'s house style).
- Epic is read from `customfield_10006` (the classic "Epic Link" field — a plain epic key string like `LPDA-1777`, or empty if the issue isn't linked to an epic). Same field `create_issue` writes to in `jira_client.py`, and the same mechanism `epic_aliases.py` resolves dictated aliases into.
- "Moved to Done" means a transition into status `Done` only. A sprint's Done *category* also holds Rejected and Verify (test failed), which this export does not include unless the user moves them to Done. TRSC-3074 (Rejected) was moved to Done by the user so it would be exported (2026-12-03).
- Sprint data comes from the `customfield_10005` Sprint field on the issues, parsed with a regex (it is a legacy greenhopper string); `jira.sprints(board_id)` was tried and is not ordered newest-first, so don't switch to it without paging.
