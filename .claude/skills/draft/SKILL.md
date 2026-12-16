---
name: draft
description: 'Turn any story or requirements the user posts (rough notes, detailed requirements, a ready draft, or an existing JIRA issue) into a draft that follows the story conventions, grounded in JIRA, the code and screenshots, with numbered open questions underneath. Small drafts stay in chat; several stories, big drafts or an explicit request go to a file in test 1/drafts/stories. Use when the user posts a story or requirements, asks to analyse, review, check or draft a story, asks for questions only on a story, asks to save a draft to a file, or types /draft. Never writes to JIRA.'
argument-hint: '[requirements, a draft, or an issue key] [questions only] [to a file]'
---

# Draft a Story

## When to Use
- The user posts a story or requirements in any form: rough notes, detailed requirements or a ready draft. There is no separate mode per form: the more the user gives, the closer the draft stays to it. This runs without being asked.
- The user asks to analyse, review or check a story (pasted, or an issue key), or to draft it, save it to a file, or types `/draft`.
- **Questions only:** when the user says so, typically for someone else's story in JIRA, give only the numbered open questions, no rewrite.
- Creating the story is not part of this skill: that's `/create` after the user's go, or `/syncdraft create` for a file. If the user says to create a posted draft as is, skip this skill and go to `/create`.

## Sources
1. **The user's input**, the most recent unless they point at something earlier. Explicit text or instructions given with the request win (e.g. "use this version instead: ..."). If it's unclear which content is meant, ask.
2. **JIRA**, when an issue key is given or already being discussed: summary, description and comments with `python jira_view.py show <KEY>` ([jira_view.py](../../../test%201/jira_view.py)); when the revision has to start from the exact wiki text, `python jira_edit.py raw <KEY>`. The input may be requirements that aren't in JIRA yet; don't mention a missing key.
3. **Product**: ALP IL when the user says so or the issue has an ALP IL component (`product_of(issue)` in [products.py](../../../test%201/products.py)); otherwise Bistro Connect (see [Products](../../../CLAUDE.md#products)). For ALP IL, skip the code and the conventions marked *(Bistro Connect only)*.
4. **Code** (Bistro Connect only): the `trsc-client` and `trsc-gateway` folders, available when [jira-story-tool.code-workspace](../../../jira-story-tool.code-workspace) is open. Use them only to check that the requirement is feasible and to surface a technical limitation or dependency the story doesn't address, per the [Code-grounding scope](../../docs/story-conventions.md). If the workspace isn't open, carry on without it and don't mention it.
5. **Screenshots** in `test 1/analysis-context/<feature>/current/` (the UI today) and `.../reference/` (the target design), if present; view them. Don't mention it when there are none. For the offer emails (Kompakt, Kompakt Extra, Detail), look at the real emails with [`/emailpreview`](../emailpreview/SKILL.md) instead of waiting for screenshots. For what NLT can return, use [`/nlt`](../nlt/SKILL.md).
6. **The [story conventions](../../docs/story-conventions.md)**, including the completeness lens: read the file before writing.

## Procedure
1. **Gather** the sources above.
2. **Write the draft**, following the conventions:
   - Use only what the sources support; never invent details. A gap goes into the draft only when the fix is mechanical (an established convention or an existing fallback pattern). Anything that needs a decision becomes an open question instead; when you do fold a gap in, say so in the reply.
   - Keep Technical Details at the business and data level (external systems, data fetched, mapping to UI elements), never file paths, functions or classes from the code.
   - Write it in JIRA wiki markup (`*Background*` headings, `* item` bullets, not `-`), so it transfers to JIRA as is; in a `.md` file, code blocks are ``` fences (see the conventions).
   - Keep any `issue:` / `epic:` / `component:` / `points:` lines the user gave. A file draft needs `epic:` and `component:` lines for `/syncdraft create`; if they aren't known, add them as an open question.
   - Not flagged: missing optional sections (Background, Design, Technical Details), and a first description line that repeats the summary (the user does that on purpose for simple stories).
3. **List the open questions**, numbered so the user can answer by number: decisions the draft needs, gaps from the completeness lens, and code findings that affect feasibility or reveal a limitation (e.g. "NLT doesn't return this field"). Cite only what was actually found; never a code reference or screenshot observation that wasn't.
4. **Place it** (next section) and reply.

## Chat or file
In this order:
1. **Several stories** → a file, always: a named multi-story file `test 1/drafts/stories/<topic>-stories.md`, one `## Story N — <title>` block per story in the format [`/syncdraft`](../syncdraft/SKILL.md) reads.
2. **The user asks for a file** → a file.
3. **A big draft** → a file: more than **8 acceptance criteria** bullets, a description over **40 lines**, or a Technical Details section with a code or data-mapping block.
4. **Otherwise** → chat only.

Once a story is in a file, later rounds update that file, even if the draft gets smaller. If a chat draft passes the limits while iterating, move it to a file at that point and say so.

**Which file:**
- A story that already has a draft file (a named `KEY-….md` copy, or a block in a multi-story file) → update that file. If it's synced with JIRA, check it with `/syncdraft` first, since the user also edits stories in JIRA.
- Otherwise a single story goes to `test 1/drafts/stories/item.md`, reused for whichever story is current. Overwrite it without keeping a backup copy, and say so when it held a different story, in case the user had unfinished edits there.

**In the file**, open questions go in the story's `*Open questions*` list (`- **Q:** …`), the format `/syncdraft` reads.

**Register the file** with `add_artifact_or_reference` (`type: 'file'`, `isArtifact: true`) so it opens from the chat.

## Reply
- **Chat draft:** the full draft rendered as Markdown, then the numbered open questions.
- **File draft:** don't repeat the draft in chat. Give a short summary (what the story covers, or what changed this round), the numbered open questions, and the file link. Pushing the file to JIRA is a separate step: `/syncdraft push` (`--key <KEY>` for `item.md`), or `/syncdraft create` for new stories.
- **Questions only:** just the numbered open questions.
- Don't end by suggesting other skills; the user knows them.

## Notes
- Never writes to JIRA; it only reads (`jira_view.py show`, `jira_edit.py raw`).
- `test 1/drafts/` is gitignored scratch.
