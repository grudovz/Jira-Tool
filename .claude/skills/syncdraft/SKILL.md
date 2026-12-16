---
name: syncdraft
description: 'Keep a draft file in test 1/drafts/stories (one story, or several as "## Story N — KEY" blocks) and its JIRA stories in sync: check what changed in JIRA since the last sync (real description edits with their author, new comments), bring JIRA''s real changes into the file (pull) without disturbing its formatting, send file edits to JIRA (push), or create the stories of a new draft (create). Use when the user asks whether stories changed or got comments, to reflect JIRA changes or answers in a draft file, to update stories in JIRA from a draft file (item.md included), to create drafted stories from a file, or types /syncdraft. Do not write one-off scripts for this.'
argument-hint: '[draft file, e.g. drafts/stories/some-stories.md or drafts/stories/TRSC-1234-short-title.md]'
---

# Sync a Draft File with JIRA

## When to Use
- The user asks whether stories changed in JIRA or got comments, wants JIRA edits or answers reflected in a draft file, wants stories updated from a draft file, or wants drafted stories created from a file.
- Draft files in `test 1/drafts/stories/` in the format below. A multi-story file may start with a `# Title` line and hold other sections (an intro, a "Resolved / informed by" list); only its `## Story N` blocks are synced. A file with no `## Story N` blocks whose first line is a markdown heading, for example notes on a story that is not in JIRA yet, is not a story file, and the helper stops with an error saying so.

## File format
- **Several stories:** one `## Story N — KEY` block each.
- **One story:** the same block without the `## Story` heading, so the file starts with the summary line and not with a `#` heading. The key is the one the file name starts with (`TRSC-1234-short-title.md`) or `--key`. `item.md` has no key in its name and is reused for whichever story is current, so without `--key` it is a story that is not in JIRA yet.
- **Block:** the summary on the first line, optional `issue:` / `epic:` (or `feature:`) / `component:` / `points:` lines, then the description in JIRA wiki markup with code blocks as ``` fences, an optional `*Open questions*` list written `- **Q:** text` followed by `  **A:** answer`, and `---` between stories. Only the fences and the Q/A bullets are converted for JIRA; line endings of the file are kept.

## Procedure
`pull`, `push` and `create` only show what they would change until `--apply` is added. Run each without it first, show the result, and add `--apply` only after the user's go (step 2). `check` and `ack` never write to JIRA or the draft; they only update the sync record in `drafts/stories/.sync/`.

Run from `test 1`:
```
python draft_sync.py <check|pull|push|create|ack> "drafts/stories/<file>.md" [--key KEY] [--apply] [--force] [--only KEY_OR_NUMBER ...]
```
1. **Check** (`check`): per story it says in sync, edited in the file, edited in JIRA, edited in both (conflict), differs (this file was never synced with the story) or not in JIRA yet. It lists the JIRA changes since the last sync with author and time, and new comments, in full (one over 3,000 characters is cut, and the cut is marked). What the JIRA editor changes when someone saves a story (blank lines, spaces before bullets, a code block's language) is ignored; indentation inside a code block still counts, so the diffs show real changes only. The first run on a file records JIRA's text as the baseline and shows existing comments once. State who edited something only from this output: the user's own account also covers pushes made through this tool.
2. **Report to the user** what changed, what it answers or changes in the stories, and what you propose to edit. Wait for the user's go before changing story text or writing to JIRA.
3. **Pull** (JIRA to file): `pull` shows the diff, `pull --apply` applies only JIRA's real changes, so the formatting of the file stays, and saves the previous file as `drafts/stories/.sync/<file>.bak`. Answers typed after `*A:*` in JIRA come back as `**A:**` lines. Comments are not copied into the file; summarise them for the user and record what they answer. Decide separately whether an answer changes story text, and edit the file for that.
4. **Push** (file to JIRA): after editing the file, `push` shows the real changes (a long line that changed appears on one `~` line as the changed words, `[-removed-]` and `{+added+}`); after the user's go, `push --apply`. It sends the summary and description only when they really changed (the description in the file's formatting), verifies the result and records the new sync state. Epic, component, points and status are never touched on existing stories.
5. **Create**: `create` lists what would be created. Every story needs `epic:` (a key or an alias from `epic_aliases.py`) and `component:` lines; several components are comma-separated (`Service center, Mail Service`): the first is used at creation and the others are added right after, as `/create` describes. All stories are validated before any is created. After the go, `create --apply` creates them and writes each key into its heading; a single story from `item.md` is saved as `KEY-slug.md` next to it, and that copy is the file to use from then on. If JIRA refuses a story midway, the keys of those already created stay in the file and running `create` again only creates the rest. The default epics are in `/create`.
6. **Acknowledge** (`ack`) marks the current comments and changes as seen when nothing needs doing about them; otherwise the next `check` lists them again.

## Rules
- **Which story:** the key is never guessed or remembered. It comes from the heading, the file name or `--key`, and a file-name key and `--key` must agree. A file is only written to a story it has been synced with before: the first time (state "differs") show the diff, check that story and key are right, and only then use `--force`. Every write line shows JIRA's current title, so read it.
- Conflicts are never merged automatically: show both diffs, let the user decide, and only then use `--force` (the other side's edit is overwritten).
- Use `--only` to limit the stories, by key or by story number.
- Don't write conversion or push scripts by hand. If the helper can't do something, extend `draft_sync.py` and its tests in `tests/test_draft_sync.py` (JIRA is faked there) instead of working around it. A story with no draft file is edited with `jira_edit.py replace` instead (see CLAUDE.md).
- Read only the part of a draft you are editing (Read with offset and limit): `check` already says what changed, so re-reading a whole draft file wastes tokens.
- Keep the file and JIRA identical in text, including answers in the `**A:**` lines.
