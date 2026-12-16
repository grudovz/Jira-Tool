# JIRA Story Tool

## Project purpose
An internal tool for creating, updating, commenting on, and analysing JIRA issues. Used by a single developer/BA with Dragon NaturallySpeaking voice input.

## Products
The team works on two products, both in the TRSC JIRA project, told apart by component. The components are listed once, in `PRODUCTS` in [products.py](test%201/products.py); use it (`product_of(issue)`, `components_for(name)`, `component_clause(name, exclude=...)`) instead of copying the component names into a skill.
- **Bistro Connect** — the main product, component `Service center`. The default whenever the story isn't ALP IL. Everything applies to it in full: all of the [story conventions](.claude/docs/story-conventions.md), including the Bistro-only ones, the code grounding in `trsc-client`/`trsc-gateway`, and the Bistro staging skills (`/tester`, `/prototype`, `/regression`). Stories about the mail service or the email templates (Kompakt, Kompakt Extra, Detail) also get the component `Mail Service` (how: see `/create`).
- **ALP IL** — components `ALP IL - Administration`, `ALP IL - Operation`, `ALP IL - Reservation`. A story is ALP IL when the user says so (e.g. "this draft is for ALP IL") or when the JIRA issue has one of these components. Only the general story conventions apply; the Bistro-only ones don't. Its repositories aren't available yet, so there is no code grounding for it: don't search the Bistro code for an ALP IL story. Same team as Bistro Connect: `/fetchstaging` and `/releasenotes` leave ALP IL out because it's tested separately; don't leave it out of any other search unless the request says so.

## Skills
Day-to-day work happens in VS Code chat (Claude or Copilot), which calls `jira_client.py` through terminal one-liners or small temp scripts; there is no UI. Reusable steps are skills in `.claude/skills/<name>/SKILL.md`, and each skill's description says when to use it. In skill snippets, `python …` means the project's venv, run from `test 1`: `.venv/Scripts/python.exe` in bash, `.\.venv\Scripts\python.exe` in PowerShell.
- **Stories:** [`/draft`](.claude/skills/draft/SKILL.md), [`/create`](.claude/skills/create/SKILL.md), [`/syncdraft`](.claude/skills/syncdraft/SKILL.md), [`/comment`](.claude/skills/comment/SKILL.md)
- **Reading JIRA:** [`/fetch`](.claude/skills/fetch/SKILL.md), [`/search`](.claude/skills/search/SKILL.md), [`/fetchstaging`](.claude/skills/fetchstaging/SKILL.md), [`/fetchbacklog`](.claude/skills/fetchbacklog/SKILL.md), [`/fetchmentions`](.claude/skills/fetchmentions/SKILL.md)
- **Recurring:** [`/releasenotes`](.claude/skills/releasenotes/SKILL.md), [`/exportsprintreview`](.claude/skills/exportsprintreview/SKILL.md)
- **PI planning:** [`/createobjectives`](.claude/skills/createobjectives/SKILL.md), [`/createrisks`](.claude/skills/createrisks/SKILL.md), [`/systemdemo`](.claude/skills/systemdemo/SKILL.md)
- **Bistro Connect:** [`/tester`](.claude/skills/tester/SKILL.md), [`/prototype`](.claude/skills/prototype/SKILL.md), [`/emailpreview`](.claude/skills/emailpreview/SKILL.md), [`/nlt`](.claude/skills/nlt/SKILL.md)
- **Other:** [`/copilotmessage`](.claude/skills/copilotmessage/SKILL.md), [`/sharesecret`](.claude/skills/sharesecret/SKILL.md)

## Story writing
The team's story conventions (description structure, acceptance criteria, terminology, the completeness lens, code-grounding scope, and the Bistro-only conventions) are in [.claude/docs/story-conventions.md](.claude/docs/story-conventions.md). Read that file before drafting, revising or creating a story. Add new conventions there.
- **Any story or requirements the user posts**, from rough notes to a ready draft, or an existing story to review, go through [`/draft`](.claude/skills/draft/SKILL.md) without being asked: it writes the draft, lists the open questions, and decides whether the draft stays in chat or goes to a file. Creating it is a separate step after the user's go: `/create`, or `/syncdraft create` for a file. If the user says to create a posted draft as is, go straight to `/create`.

## Attachment handling
When a message that posts a JIRA comment or updates an issue's description or fields includes pasted images (through `/comment`, or a plain "add a comment" / "update this issue" request), attach every image to that issue with `attach_file(issue_key, path)` from [jira_client.py](test%201/jira_client.py), passing the image's path as is. Standing approval, no need to ask. This doesn't apply to `/create` (it has its own `attachments` parameter) or `/draft` (never touches JIRA). No pasted image: nothing to do, don't mention it.

## Sharing passwords
Standing rule: never put a password, API key, token or other credential into anything other people read: a JIRA issue or comment, a `/copilotmessage` draft, a story, a draft file, or chat text meant to be forwarded. Share it as a one-time Yopass link made with `/sharesecret` instead, without waiting to be asked. Making the link is approved in advance: the secret is encrypted locally and only the encrypted text goes to the Yopass server. Prefer secrets already in `test 1/.env` (`--env NAME`), so their values never appear in the chat.

## Everyday helpers
Use these instead of writing a one-off script (run from `test 1`):
- **Showing issues**, in plain chat too: `python jira_view.py show KEY …` (`list --jql` for several, `search` for `/search`'s table), in the format `/fetch` documents.
- **Changing a story's live text** when it has no draft file (draft files go through `/syncdraft`): `python jira_edit.py raw KEY` for the exact current text, then `replace KEY <edits file>` for the dry run with its diff, and the same command with `--apply --expect <hash>` after the user's go. **Who edited a story, and when:** `python jira_edit.py changelog KEY`.
- **Before every push:** `python pre_push.py`. Push only after it prints `PRE-PUSH OK`; it never pushes itself. It only knows the values in `test 1/.env`, so still read the outgoing diff for other internal names, IDs or links.

## Files
```
test 1/
  jira_client.py       — JIRA API wrapper.
  jira_view.py, jira_edit.py, pre_push.py
                       — the everyday helpers above.
                         jira_client.py and these three are core files: don't refactor them without asking first;
                         change only what a task needs, together with their tests.
  epic_aliases.py      — EPIC_ALIASES dict (editable) + resolve_epic_alias (off-limits); the `bug fixing` / `general maintenance` keys change every PI.
  products.py          — the products and their TRSC components (see Products).
  jira_markup.py       — JIRA wiki markup to Markdown, for display.
  attachment_helper.py, objectives_helper.py, risks_helper.py, draft_sync.py
                       — Python helpers of /fetch, /createobjectives and /systemdemo, /createrisks, /syncdraft.
  nlt_client.mjs, email_preview.mjs, yopass_link.mjs
                       — Node helpers of /nlt, /emailpreview, /sharesecret; run with `node --use-system-ca` (corporate certificate chain); `npm install` here once.
  .env                 — secrets and internal hosts, gitignored; .env.example lists the variables.
  drafts/              — gitignored scratch for drafts and skill output; each skill names its own file or subfolder.
    stories/           — story drafts (item.md, KEY-….md copies, multi-story files), notes about them (questions, handovers), and their /syncdraft records in .sync/.
  temp/                — gitignored scratch for large fetch/search output; never use the project root or drafts/ for it.
  analysis-context/, attachment_cache/
                       — gitignored: screenshots for /draft, cached JIRA attachments.
  tests/               — unit tests (see Testing conventions).
```

## Architecture rules
- One copy only: skills live in `.claude/skills/<name>/SKILL.md`, reference shared by several skills in `.claude/docs/`, and these instructions in this `CLAUDE.md`. Claude Code and Copilot (VS Code and CLI) both read them, so don't recreate `.github/skills/` or `.github/copilot-instructions.md`. Content only one skill needs goes in that skill, not here.
- The `tester` subagent has two user-level copies that must stay functionally in sync: `~/.claude/agents/tester.md` (Claude Code) and `~/.copilot/agents/tester.agent.md` (Copilot). Apply every change (procedure, rules, report format, Playwright server args) to both in the same turn; only the frontmatter and shell syntax (bash vs PowerShell) may differ. Both use the notes in `~/.claude/agent-memory/tester/`.

## Team members
Known team members and their JIRA usernames live in [team-members.md](.github/team-members.md) — gitignored and local-only, since the repo is public. Check it first to disambiguate `@name` mentions (`/comment`) and ad-hoc assignee requests (e.g. "assign this to X"); only fall back to `jira.search_users` for names not listed there. Add a row there whenever an ambiguous name gets resolved through other context. If the file is missing (e.g. fresh clone), skip straight to `search_users`.

## JIRA status mapping (internal enum)
The user talks about statuses with internal names. Translate them to JIRA's names when acting (e.g. "move this to on staging", "what's blocked right now"), and show JIRA's statuses by their internal names when reporting.

| JIRA status | Internal status |
|---|---|
| To Do | to do |
| New | blocked |
| In Progress | in progress |
| In Review | code review |
| To Refine | on dev |
| In Test | on staging |
| Verify | test failed |
| Done | approved |

- The row order is also the canonical status order: whenever several issues are shown, arrange them in this order, not JQL/JIRA return order.
- The table is for TRSC's workflow as configured today; re-confirm it for any other project. A status not in the table: ask the user what it maps to and add it here, don't guess.
- Change a status only with `transition_issue(issue_key, transition_name)` in [jira_client.py](test%201/jira_client.py), passing the JIRA status name: every transition is named after the status it moves to. `create_issue` and `update_issue` can't set a status.

## Dictation
Keep drafts, comments and anything the user edits easy to dictate over with Dragon NaturallySpeaking: plain text and standard inputs, short distinct labels.

## Testing conventions
- Use `pytest`
- Mock `jira_client.jira` using `unittest.mock.patch` for any test touching JIRA logic
- Do not write tests that hit the real JIRA API
- Suggest updates to the existing tests, or to write new tests whenever any updates to the code would require that.
- After changing code that has tests, run them: `pytest` from `test 1`, and `node --test` on the matching file in `test 1/tests/` for the `.mjs` helpers. Fix the failures the change caused. Report any that remain or predate the change, with the output. If a test has to change because the behaviour changed on purpose, say so.

## Environment variables
Secrets and internal hosts go in `test 1/.env`, never in a committed file, because the repo is public. [test 1/.env.example](test%201/.env.example) lists every variable and what uses it; add new ones there as well.
