---
name: create
description: 'Create a new JIRA issue (story, bug, task) from the story agreed with the user in chat or in a reviewed draft file, once they say go. A story the user posts goes through /draft first, unless they say to create it as is. Use when the user asks to create, raise or log an issue, says go on a drafted story, or types /create.'
argument-hint: '[optional: a ready draft, with any issue:/epic:/component:/points: lines]'
---

# Create a JIRA Issue

## When to Use
- The user asks to create/raise/log a story, bug or task — usually right after we drafted it together (in chat or in a draft file under `test 1/drafts/stories/`) and they say "go".
- The user posts a story and asks to create it: it goes through [`/draft`](../draft/SKILL.md) first (rule in [CLAUDE.md](../../../CLAUDE.md#story-writing)), and is created after the user's go on the result. If they say to create it as is, create it straight away.

## Mode
Create only after the user has explicitly said go or asked for it — never from a half-agreed draft. The user's go is the confirmation: state the fields and create in the same turn, pausing only if the epic or component is unclear.

## Story fields
The user gives the story fields as plain lines before the description, which you read yourself (there is no parser):
```
<summary>
issue: <Story, Bug, Task ...>      (optional)
epic: <key or name>                (optional; "feature:" also means epic)
component: <value>                 (optional)
points: <number>                   (optional; "point:" also works)
<description — everything else>
```
If a line is unclear, ask rather than guess.

## Default epics
When the user doesn't name an epic, choose it from the kind of work (the names are `EPIC_ALIASES` entries in [epic_aliases.py](../../../test%201/epic_aliases.py)):
- **Bugs** (issue type Bug) → `bug fixing`.
- **General maintenance** → `general maintenance`.
- **Bistro Connect feature work** → `bistro enhancements` (also the `create_issue` fallback).
- Anything else → ask.

`bug fixing` and `general maintenance` are per-PI pseudo-features (e.g. `_Bug Fixing 27.1`), so their keys change every PI: when the user gives the new keys, update just those two entries in `EPIC_ALIASES`. State the epic and its key in the read-back so the user can correct it.

## Procedure
1. **Assemble the fields** from the agreed draft. Nothing is reformatted for you, so the text must already be final. If the user posted the draft themselves (plain text or Markdown), converting it is your job — they shouldn't have to ask — and say in one line what you changed, since the stored text will differ from what they posted:
   - `summary`.
   - `description` in JIRA wiki markup: section headings and Acceptance Criteria sub-headings as `*Background*`, `*Functional Requirements*`, bullets as `* item` (not `-`), code and ASCII diagrams as `{code}...{code}` (convert markdown fences if the draft came from a `.md` file), inline monospace as `{{x}}`, links as `[label|url]`; sentences capitalised.
   - `issue_type` — Story unless the user says otherwise. Bugs use the format in "Bug description format" below.
   - `epic_link` — a key like `LPDA-3396` is used as is; a name is looked up in `EPIC_ALIASES` in [epic_aliases.py](../../../test%201/epic_aliases.py) (`resolve_epic_alias("epic: <name>")` does it; the user's "feature" means epic). If the user doesn't name one, use "Default epics" above.
   - `component` — by product (see [Products](../../../CLAUDE.md#products)): Bistro Connect is `Service center`; ALP IL is one of `components_for("ALP IL")` in [products.py](../../../test%201/products.py), so ask which if the user hasn't said. Optional `story_points`. Mail service or email template stories (Kompakt, Kompakt Extra, Detail) also get the `Mail Service` component, because the team maintains the Mail service templates; don't use `LPD:SC:MailService`, `LPD:SC:HTMLMail` or `SC - Print and email templates` for them. `create_issue` takes one component, so add both afterwards with `update_issue(key, fields={"components": [{"name": "Service center"}, {"name": "Mail Service"}]})`.
2. **State the fields in chat** — summary, type, epic (with key), component, points — then create. Always pass `epic_link` and `component` explicitly: when omitted, `create_issue` falls back to `DEFAULT_EPIC_LINK` and `DEFAULT_COMPONENT` in [jira_client.py](../../../test%201/jira_client.py), which are Bistro Connect's (currently `LPDA-3397` / `Service center`). That is right for a Bistro Connect story and silently wrong for anything else. When the user hasn't named an epic, choose it by "Default epics" above; when they haven't named a component and the story isn't clearly Bistro Connect, ask first.
3. **Create the issue** with `create_issue` in [jira_client.py](../../../test%201/jira_client.py). Write a small temp script with the Write tool (descriptions are multi-line and quote-heavy; `test 1/temp/` is gitignored scratch) and run it from `test 1`:
   ```python
   import sys
   sys.path.insert(0, ".")
   from jira_client import create_issue, issue_url

   i = create_issue(summary="...", description="...", issue_type="Story", epic_link="LPDA-3396", component="ALP IL - Operation")
   print(i.key, issue_url(i.key))
   ```
   Stories in a draft file (`item.md`, a named copy or a multi-story file): use `/syncdraft` (`draft_sync.py create`), which converts the draft, requires `epic:` and `component:` lines (several components comma-separated, such as `Service center, Mail Service`: the extra ones are added by the follow-up update above), validates every story before creating any, and records the keys: in the headings, or for a single story in a named copy `KEY-slug.md`.
4. **Confirm back** with the key and link printed by the script (`issue_url`, never typed by hand).

## Bug description format
The user usually gives rough guidelines (what they did, what should happen). Format them yourself into this shape; don't invent steps or results, and ask if the steps or the expected result are missing:
```
Tested in version: <version>

*Steps*

1) <step 1>
2) <step 2>

*Expected result:*

<expected result>
```
`Tested in version` is the client version deployed on staging: in `Desktop/projects/BC/trsc.service-center-client`, run `git fetch` and read `version` from `git show origin/staging:package.json`. State it in the read-back, so the user can correct it (e.g. for a bug found in production).

## Notes
- Never invent or silently correct field values — surface anything that looks wrong and let the user decide.
- **Exception**: don't flag the description's first line repeating the summary verbatim. The user does this deliberately for simple stories — it's a known convention, not a duplication artifact.
- `epic_aliases.py`: edit the `EPIC_ALIASES` dict directly for new epic name → key pairs; `resolve_epic_alias` itself is off-limits.
- Updating existing stories from a draft file is `/syncdraft`; other description edits use `jira_edit.py replace` (dry run first, see CLAUDE.md); `/comment` adds comments.
