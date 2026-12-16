---
name: fetch
description: 'Fetch and display the details of a single JIRA issue by key. Use when the user asks to "fetch"/"retrieve"/"get" details for an issue, or types /fetch, giving a full key or shorthand digits. Also triggers on a bare issue key/number with no other wording at all (e.g. just "2942") — a deliberate shortcut for voice dictation.'
argument-hint: '[issue-key]'
---

# Fetch JIRA Issue Details

## When to Use
- The user asks to fetch/retrieve/get details for a specific issue, or types `/fetch`
- **A bare issue key or shorthand digits with nothing else** (e.g. "2942", "TRSC-2942") — treat this alone as an implicit `/fetch` request, no "fetch"/"get"/"retrieve" wording needed. This is a deliberate shortcut for dictation — saying just the number should be enough.
- A single, known issue key is given (full or shorthand) alongside other wording — for searching by keyword, assignee, or status instead of a specific key, that's a separate `/search` skill, not this one

## Procedure
1. **Resolve the issue key**: a full key (e.g. `TRSC-2294`) or shorthand digits (e.g. `2294`; the helper prefixes `DEFAULT_PROJECT` from [jira_client.py](../../../test%201/jira_client.py)). Never guess — ask if no key is given.
2. **Show it** with [jira_view.py](../../../test%201/jira_view.py), and relay its Markdown in chat as is, apart from the `CACHED` lines at the end:
   ```
   python jira_view.py show <KEY> --cache
   ```
3. **Register the attachments**: each `CACHED` line is `CACHED<TAB><label><TAB><file URI>` for a file `--cache` downloaded to `attachment_cache/` (files cached before are not downloaded again). Register each via `add_artifact_or_reference`: `type: 'file'`, `isArtifact: false` (cached JIRA content, a reference, not an artifact), `label` and `uri` from the line. This is a clickable-link registration only — never inline-render the image in chat (Markdown image embeds render too small in this host). No attachments → no `CACHED` lines, nothing to do or mention.
4. **Do not show** Reporter, Priority, Created/Updated dates, or Story Points by default — only fetch and display these if the user explicitly asks for them in that request.

## What `jira_view.py` prints
These are the display rules; the helper implements them, so change [jira_view.py](../../../test%201/jira_view.py) and its tests together with them. `/fetchstaging` and `/fetchbacklog` use the same format.
- **Key and summary** — the key linked with `issue_url(<KEY>)`, then the summary.
- **Condensed metadata line** — values only, no field labels, pipe-separated, in this fixed order: `<Issue Type> | <Status> | <Assignee> | <Epic Link> | <Component(s)>`.
  - Status is the internal status from the mapping table in [CLAUDE.md](../../../CLAUDE.md) (e.g. "on staging", not "In Test"). A status not in the table shows its raw JIRA name with "(unmapped)"; don't guess a mapping.
  - An empty Assignee, Epic Link or Component segment is dropped rather than left blank (an accepted trade-off for a shorter, dictation-friendly line).
- **Description** in full, **Comments** newest first (author, then body), **Attachments** by filename.
- Description and comments are converted from JIRA wiki markup to Markdown with `jira_markup.to_markdown()`. Never show raw JIRA markup or wrap it in a code fence.
- **Empty fields are left out entirely** — no "Unassigned", "No comments" or similar placeholders. Key, Summary, Issue Type and Status are always present.

## Notes
- Purely read-only against JIRA. Downloading attachments to the local cache is the one side effect.
- `attachment_helper.py` may be changed, but keep it a thin wrapper.
