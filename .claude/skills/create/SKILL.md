---
name: create
description: 'Create a new JIRA issue (story, bug, task) via jira_client.py. Default: from the story agreed in chat or in a reviewed draft file, once the user says go. Also accepts pasted text in the fixed summary / epic: / component: layout, parsed with story_parser.py. Use when the user asks to create, raise or log an issue, says go on a drafted story, or types /create.'
argument-hint: '[optional: pasted issue text in the fixed layout]'
---

# Create a JIRA Issue

## When to Use
- The user asks to create/raise/log a story, bug or task — usually right after we drafted it together in chat (or in a draft file under `test 1/drafts/`) and they say "go". This is the normal path: **create from the conversation**.
- The user pastes text in the fixed dictation layout (see "Paste path" at the end) and asks to create it. Rare.

## Mode
- **From the conversation:** create only after the user has explicitly said go or asked for it — never auto-create from a half-agreed draft. The user's go is the confirmation: state the fields and create in the same turn, pausing only if the epic or component is unclear.
- **Paste path:** `AUTO_CREATE: true` — proceeds straight to creating after parsing, no confirmation. Flip to `false` to require confirmation again.

## Procedure — from the conversation
1. **Assemble the fields** from the agreed draft. Nothing is reformatted for you, so the text must already be final. If the user posted the draft themselves (plain text or Markdown), converting it is your job — they shouldn't have to ask — and say in one line what you changed, since the stored text will differ from what they posted:
   - `summary`.
   - `description` in JIRA wiki markup: section headings and Acceptance Criteria sub-headings as `*Background*`, `*Functional Requirements*`, bullets as `* item` (not `-`), code and ASCII diagrams as `{code}...{code}` (convert markdown fences if the draft came from a `.md` file), inline monospace as `{{x}}`, links as `[label|url]`; sentences capitalised.
   - `issue_type` — Story unless the user says otherwise. Bugs use the format in "Bug description format" below.
   - `epic_link` — a key like `LPDA-3396` is used as is; a dictated name is looked up in `EPIC_ALIASES` in [epic_aliases.py](../../../test%201/epic_aliases.py) (`resolve_epic_alias("epic: <name>")`).
   - `component`, and optional `story_points`.
2. **State the fields in chat** — summary, type, epic (with key), component, points — then create. Always pass `epic_link` and `component` explicitly: when omitted, `create_issue` falls back to `DEFAULT_EPIC_LINK` and `DEFAULT_COMPONENT` in [jira_client.py](../../../test%201/jira_client.py), which are Bistro Connect's (currently `LPDA-3397` / `Service center`). That is right for a Bistro story and silently wrong for anything else, so if the user hasn't named them and the story isn't clearly Bistro Connect, ask first.
3. **Create the issue** with the existing `create_issue` in [jira_client.py](../../../test%201/jira_client.py) — do not modify that file. Write a small temp script with the Write tool (descriptions are multi-line and quote-heavy; `test 1/temp/` is gitignored scratch) and run it from `test 1`:
   ```python
   import sys
   sys.path.insert(0, ".")
   from jira_client import create_issue, issue_url

   i = create_issue(summary="...", description="...", issue_type="Story", epic_link="LPDA-3396", component="ALP IL - Operation")
   print(i.key, issue_url(i.key))
   ```
   Several stories from one draft file: create them in the same script and report every key, then add each key to its heading in the file (e.g. `## Story 1 — TRSC-1234`) so the file stays linked to JIRA.
4. **Confirm back** with the key and link printed by the script (`issue_url`, never typed by hand).

## Bug description format
A Bug's description uses this shape on both paths:
```
Tested in version: <DEFAULT_APP_VERSION>

*Steps*

1) <step 1>
2) <step 2>

*Expected result:*

<expected result>
```
- The version is `DEFAULT_APP_VERSION` in [bug_parser.py](../../../test%201/bug_parser.py) — the single source of truth for the current application version. Update it there when the user gives a new one; never hardcode it anywhere else.
- `parse_bug_description` builds this shape from the dictated layout: a `Steps` header line, one step per line, a blank line, then the expected result. From the conversation you can write the final shape by hand or run that raw layout through it. It returns `None` when the text doesn't match — leave the description as written and say so rather than guessing.

## Paste path (rare)
Text in the fixed, dictation-friendly layout:
```
<summary>
issue: <value>       (optional)
epic: <value>        (optional, "feature:" also accepted)
component: <value>   (optional)
points: <value>      (optional, "point:" also accepted)
<description — everything else>
```
How `parse_issue` reads it (full detail in the [story_parser.py](../../../test%201/story_parser.py) docstring and `tests/test_parser.py`):
- Line 1 is always the summary — blank means `None`.
- Field lines come immediately after the summary (blank lines between are skipped), each `label: value`, case-insensitive. The first line that isn't a field line starts the description, which runs verbatim to the end; field-like lines later on are plain description text.
- `points` takes the first run of digits (`~3 or so` → 3).
- Anything not found is `None`. The parser never invents values; `create_issue` defaults apply only when a field is *omitted* from the call, so omit `None` fields instead of passing them (an empty string is not an omission).

Procedure:
1. **Resolve the raw text** — everything pasted with the request. If nothing was pasted, ask.
2. **Parse it** with `prepare_issue` in [create_helper.py](../../../test%201/create_helper.py) — epic alias → parse → (Bug only) bug format. It returns the fields as JSON plus `bug_format_applied` (`true` = reformatted, `false` = didn't match the shape and was left as parsed, `null` = not a bug). Write the raw text to a temp file first so quotes can't break it:
   ```powershell
   cd "test 1"
   .\.venv\Scripts\python.exe create_helper.py "<path to a temp file containing the raw text>"
   ```
   The text comes back **exactly as pasted**: nothing is capitalised or bolded automatically. Dictation doesn't capitalise, so when you show the result, capitalise the first letter of the summary and of ordinary prose paragraphs, and wrap bare section headings (Background, Design, Technical Details, Acceptance Criteria/AC) in `*...*` per the Description structure convention in [CLAUDE.md](../../../CLAUDE.md#story-writing-conventions). Leave markup and identifiers exactly as written, and say what you changed.
3. **Show the parsed result in chat** — Summary, Issue Type, Epic Link, Component, Story Points, Description. Call out any field that came back `None` and the default that will apply (type → Story, epic → `DEFAULT_EPIC_LINK`, component → `DEFAULT_COMPONENT`). If `summary` is `None`, stop and ask — JIRA requires one and there is no default. If `bug_format_applied` is `false`, say the description wasn't reformatted.
4. **Create per Mode**, as in step 3 of the conversation procedure, omitting any field that parsed as `None`.

## Notes
- Never invent or silently correct field values — surface anything that looks wrong and let the user decide.
- **Exception**: don't flag the description's first line repeating the summary verbatim. The user does this deliberately for simple stories — it's a known convention, not a duplication artifact.
- Do not touch `jira_client.py`, `story_parser.py`, or `bug_parser.py` — only call their existing functions. The one exception in `bug_parser.py` is the `DEFAULT_APP_VERSION` constant, which is meant to be updated directly.
- `epic_aliases.py`: `resolve_epic_alias` is off-limits like the others, but the `EPIC_ALIASES` dict is meant to be edited directly for new epic name → key pairs.
- `create_helper.py` is a thin wrapper around those functions: it's fine to touch, but keep it a wrapper — it must not reimplement or alter their behaviour.
- Updating an existing issue's description (e.g. pushing a draft file) is done ad hoc with `update_issue`; `/comment` adds comments.
