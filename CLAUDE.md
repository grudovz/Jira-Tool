# JIRA Story Tool

## Project purpose
An internal tool for creating, updating, commenting on, and analysing JIRA issues. Used by a single developer/BA with Dragon NaturallySpeaking voice input.

## Products
The team works on two products, both in the TRSC JIRA project, told apart by component. The components are listed once, in `PRODUCTS` in [products.py](test%201/products.py); use it (`product_of(issue)`, `components_for(name)`, `component_clause(name, exclude=...)`) instead of copying the component names into a skill.
- **Bistro Connect** — the main product, component `Service center`. The default whenever the story isn't ALP IL. Everything in this file applies to it in full: all of the Story Writing Conventions, including the Bistro-only ones marked below, the code grounding in `trsc-client`/`trsc-gateway`, and the Bistro staging skills (`/tester`, `/prototype`, `/regression`). Stories about the mail service or the email templates (Kompakt, Kompakt Extra, Detail) also get the component `Mail Service` (how: see `/create`).
- **ALP IL** — components `ALP IL - Administration`, `ALP IL - Operation`, `ALP IL - Reservation`. A story is ALP IL when the user says so (e.g. "this draft is for ALP IL") or when the JIRA issue has one of these components. Only the general Story Writing Conventions apply; the Bistro-only sections don't. Its repositories aren't available yet, so there is no code grounding for it: don't search the Bistro code for an ALP IL story.

## Primary workflow (current)
Day-to-day work happens directly in VS Code chat (Claude or Copilot), which calls `jira_client.py` via terminal one-liners or small temp scripts — no UI required. Reusable steps are packaged as agent skills:
- `/comment` — [.claude/skills/comment/SKILL.md](.claude/skills/comment/SKILL.md) — add a comment to a JIRA issue
- `/analyse` — [.claude/skills/analyse/SKILL.md](.claude/skills/analyse/SKILL.md) — analyse a draft story or business/technical requirements pasted into the session, grounded in the actual client/server code and UI screenshots; output stays in chat for iterative back-and-forth
- `/draft` — [.claude/skills/draft/SKILL.md](.claude/skills/draft/SKILL.md) — write the current best version of a story (latest analysis, latest input, or explicit instructions) to the scratch file `test 1/drafts/item.md` (dictation-friendly, since it's a real editor document); does not touch JIRA
- `/create` — [.claude/skills/create/SKILL.md](.claude/skills/create/SKILL.md) — create a JIRA issue via `jira_client.py` from the story agreed in chat or in a reviewed draft file, once the user says go; a ready draft the user pastes is first analysed with `/analyse` and revised in chat (see Story Writing Conventions); epic and component are always passed explicitly (default epics when none is named: bugs → `bug fixing`, general maintenance → `general maintenance`, Bistro Connect feature work → `bistro enhancements`); the bug description format and current app version are documented in the skill
- `/syncdraft` — [.claude/skills/syncdraft/SKILL.md](.claude/skills/syncdraft/SKILL.md) — keep a draft file (`test 1/drafts/*.md`: several stories, or one such as `item.md` or a named `TRSC-1234-….md` copy) and its JIRA stories in sync via `draft_sync.py`: check what changed in JIRA (real edits with their author, new comments; the JIRA editor's reformatting is ignored), pull JIRA's changes into the file without touching its formatting, push file edits to JIRA, or create the stories of a new draft; each story's last-synced text is remembered, so file edits, JIRA edits and conflicts are told apart; dry run by default and never writes without the user's go
- `/fetch` — [.claude/skills/fetch/SKILL.md](.claude/skills/fetch/SKILL.md) — fetch and display a single JIRA issue's details by key (status shown as its internal mapped status only)
- `/search` — [.claude/skills/search/SKILL.md](.claude/skills/search/SKILL.md) — search issues by keyword/assignee/status/sprint and display a compact list (Key, Summary, Component, Status, Assignee); use `/fetch` on a specific key from the results for full detail
- `/fetchstaging` — [.claude/skills/fetchstaging/SKILL.md](.claude/skills/fetchstaging/SKILL.md) — fetch every issue on staging in the current sprint and display each in full `/fetch`-style detail (description, comments, attachments); excludes ALP IL components by default, same as `/releasenotes`
- `/fetchbacklog` — [.claude/skills/fetchbacklog/SKILL.md](.claude/skills/fetchbacklog/SKILL.md) — fetch every new backlog item created since the skill was last run, displayed in full `/fetch`-style detail; no ALP IL exclusion; tracks last-run time via `test 1/fetchbacklog_state.json`
- `/fetchmentions` — [.claude/skills/fetchmentions/SKILL.md](.claude/skills/fetchmentions/SKILL.md) — digest of new `[~zgrudov]` mentions since the skill was last run; runs daily after `/fetchbacklog` in the "Fetch JIRA backlog + mentions" host automation, or manually; tracks last-run time via `test 1/fetchmentions_state.json`
- `/releasenotes` — [.claude/skills/releasenotes/SKILL.md](.claude/skills/releasenotes/SKILL.md) — recurring (~every 2 weeks) bulk task: find TRSC issues moved to Done in a date window (the release's own start/release dates when none is given), excluding ALP IL components by default (separate product, own release notes run), and set the fixVersion (= the release) on them; then marks the release released and creates the next numbered one (start = previous release date, no release date); always confirms the matched list before writing
- `/exportsprintreview` — [.claude/skills/exportsprintreview/SKILL.md](.claude/skills/exportsprintreview/SKILL.md) — recurring (~every 2 weeks) export of TRSC issues moved to Done in a sprint (the active sprint from its real start time by default, or a named sprint / explicit dates) to a CSV (Key, Summary, Assignee, Component, Description) in `test 1/drafts/sprint review exports/` (Cowork picks it up from there), for handoff to another agent building a sprint review PowerPoint; includes ALP IL by default (same team)
- `/createobjectives` — [.claude/skills/createobjectives/SKILL.md](.claude/skills/createobjectives/SKILL.md) — once per PI: create the team's PI Objectives (LPDA, component TRS) from a priority-ordered list of epics via `objectives_helper.py`, one per epic with link, fixVersion, Iteration label, Planned Business Value and Target end; writes the drafted objectives to an editable `test 1/drafts/objectives/PI<PI>-draft.md` (and shows them in chat), and waits for approval before creating; an epic can be split into several objectives, and an objective can be uncommitted
- `/createrisks` — [.claude/skills/createrisks/SKILL.md](.claude/skills/createrisks/SKILL.md) — create risks (LPDA, issue type Risk, component TRS) for the epics or PI objectives the user names, in the pattern of the earlier PI risks ("Because …, if …, we risk …", Severity and Probability picked by the skill, one link to the epic, status Owned, the owner the user names) via `risks_helper.py`; writes an editable draft `test 1/drafts/risks/PI<PI>-risks.md`, checks it, and always waits for approval before creating
- `/systemdemo` — [.claude/skills/systemdemo/SKILL.md](.claude/skills/systemdemo/SKILL.md) — around each system demo: before, add the TRS objectives in Reviewing to the upcoming demo's section of the PI's System Demos Confluence page (via the mcp-gateway Confluence tools); after, set Actual Business Value, move them to Done / Partially Done and fill the ABV on the page; always confirms before writing
- `/tester` — [.claude/skills/tester/SKILL.md](.claude/skills/tester/SKILL.md) — test one ticket's ACs / expected results on Bistro staging via the user-level `tester` subagent (`~/.claude/agents/tester.md`, its own headless Playwright browser that only loads for this skill); shows a pass/fail report with evidence in `test 1/drafts/ac-verify/<KEY>/`, then after the user's feedback attaches the screenshots, posts the findings as a new comment and transitions the ticket
- `/prototype` — [.claude/skills/prototype/SKILL.md](.claude/skills/prototype/SKILL.md) — build a static HTML/CSS UI prototype for a story, grounded in the real `trsc-client` component source (classes/tokens/icons) rather than invented styling; saved to `test 1/drafts/mockups/`, registered as an artifact and attached to its story (the rules are in the skill)
- `/copilotmessage` — [.claude/skills/copilotmessage/SKILL.md](.claude/skills/copilotmessage/SKILL.md) — draft short messages for other people in chat, either channel posts (title + body) or Teams messages to a person or group (body only), each with JIRA story links and one or more questions; after approval write them to the fixed file `test 1/drafts/copilot-message.md`, which also holds instructions and the request history for Copilot Cowork to send (the team chat doesn't work from VS Code); never sends anything itself
- `/emailpreview` — [.claude/skills/emailpreview/SKILL.md](.claude/skills/emailpreview/SKILL.md) — render the real offer emails (Kompakt, Kompakt Extra, Detail) from staging through the gateway's preview route, for a chosen number of offers, and open them in the browser; nothing is sent. Helper `test 1/email_preview.mjs`. Used whenever a story, analysis or prototype touches the email templates, so the real email is looked at before asking for screenshots
- `/nlt` — [.claude/skills/nlt/SKILL.md](.claude/skills/nlt/SKILL.md) — find out what NLT (the GraphQL API Bistro Connect gets offers from) can return: whether a field exists, the fields of an object or request, and live values across tour operators from fresh offers it finds itself; also compares that with what the gateway maps today. Signs in headlessly via `test 1/nlt_client.mjs` with the credentials in `.env`; read-only (only the availability/price check mutation is allowed); always shows the queries it ran
- `/sharesecret` — [.claude/skills/sharesecret/SKILL.md](.claude/skills/sharesecret/SKILL.md) — share a password or other secret as a one-time Yopass link via `test 1/yopass_link.mjs` (encrypted locally, only the link is shown; 1 week by default); the rule for when is in Sharing passwords

For code-grounded analysis of Bistro Connect stories, open [jira-story-tool.code-workspace](jira-story-tool.code-workspace) (multi-root: this folder + `trsc-client` + `trsc-gateway`) instead of just this folder.

## Attachment handling
Applies whenever a message that posts a JIRA comment or updates an issue's description/fields — via `/comment`, or an ad-hoc "add a comment"/"update this issue" request typed directly in chat — includes one or more pasted images.
- Attach each pasted image to that same issue automatically via `attach_file` in [jira_client.py](test%201/jira_client.py) — standing approval, no need to ask each time (same pattern as `/comment`'s `@mention` resolution and Done-transition check).
- Pass the image's file path directly to `attach_file(issue_key, path)` — no need to copy, re-encode, or rename it first.
- More than one image on the same message → attach all of them.
- Only applies to comment/update actions. `/create` already has its own explicit `attachments` parameter for issue creation, and `/draft` never touches JIRA — neither needs this rule.
- No pasted image on the triggering message → nothing to do here, don't mention it.

## Attachment caching for fetch skills
Applies to `/fetch` and `/fetchbacklog` (not `/fetchstaging` — deliberately excluded, its results are typically many issues per run and this isn't worth the added JIRA calls/artifact-panel clutter there). For each issue displayed that has at least one attachment:
- Download and cache them via `cache_attachments(issue)` in [attachment_helper.py](test%201/attachment_helper.py) — pass the already-fetched `issue` object (from `get_issue`/`search_issues`), no extra JIRA round-trip needed. Returns a list of `{"filename", "path"}` dicts, skipping any file already cached locally from a previous run.
- Register each cached file via `add_artifact_or_reference`: `type: 'file'`, `isArtifact: false` (it's cached external JIRA content, not something this session produced — a reference, not an artifact), `label: "<KEY> attachment: <filename>"`, `uri`/`link` set to the absolute `file://` path returned by the helper.
- This is a clickable-link registration only — never attempt to inline-render the image in chat (Markdown image embeds render too small in this host; confirmed via direct comparison on TRSC-2497 that the clickable artifact link is the preferred mechanism).
- No attachments on an issue → skip this entirely for that issue, don't mention it.

## Sharing passwords
Standing rule: never put a password, API key, token or other credential into anything other people read: a JIRA issue or comment, a `/copilotmessage` draft, a story, a draft file, or chat text meant to be forwarded. Share it as a one-time Yopass link made with `/sharesecret` instead, without waiting to be asked. Making the link is approved in advance: the secret is encrypted locally and only the encrypted text goes to the Yopass server. Prefer secrets already in `test 1/.env` (`--env NAME`), so their values never appear in the chat.

## Folder layout
```
test 1/
  jira_client.py      — JIRA API wrapper, do not refactor without asking.
  epic_aliases.py     — EPIC_ALIASES dict + resolve_epic_alias; dict is the editable exception, function is off-limits. Used by /create and /search. `bug fixing` / `general maintenance` are per-PI pseudo-features: refresh their keys when the PI changes.
  products.py         — PRODUCTS dict (product → its TRSC components) + helpers; Bistro Connect is the default product. Used by /releasenotes, /fetchstaging and to tell which conventions apply to a story.
  attachment_helper.py — Thin wrapper downloading an issue's attachments to attachment_cache/ for /fetch and /fetchbacklog.
  objectives_helper.py — Plans/creates TRS PI Objectives in LPDA for /createobjectives; lists and closes them, with System Demos page lines, for /systemdemo.
  risks_helper.py     — Creates TRS risks in LPDA for /createrisks from the Markdown draft (parse, check, create, link, move to Owned, assign); `show` reads an epic/objective.
  nlt_client.mjs      — NLT GraphQL helper for /nlt: headless playground sign-in, live schema lookups, fresh offer IDs, read-only queries. Node (`--use-system-ca`), because Python's requests fails on the corporate certificate chain.
  draft_sync.py       — Keeps a draft file (one story or several) and its JIRA stories in sync (check, pull, push, create, ack) for /syncdraft; dry run unless --apply.
  jira_markup.py      — Converts JIRA wiki markup to Markdown for display.
  email_preview.mjs   — Helper for /emailpreview: renders the offer email templates through the staging gateway's preview route and saves them to drafts/mockups/email-previews/ (staging host removed from the HTML). Node (`--use-system-ca`), same certificate reason as nlt_client.mjs.
  yopass_link.mjs     — Turns a secret (stdin, a file, or a test 1/.env value) into a one-time Yopass link; prints only the link. Node (`--use-system-ca`). See Sharing passwords.
  package.json        — Node dependencies of the .mjs helpers (openpgp for yopass_link.mjs); `npm install` here, node_modules/ is gitignored.
  drafts/             — Gitignored scratch folder for the /draft skill; item.md holds the current draft for review/dictation. copilot-message.md is the hand-over file for /copilotmessage. .sync/ holds /syncdraft's last-synced JIRA text per draft file and the backup made before a pull.
    mockups/          — Gitignored scratch folder for the /prototype skill; static HTML/CSS UI prototypes grounded in trsc-client's real source.
    ac-verify/        — Gitignored evidence screenshots from the /tester skill, one subfolder per issue key.
    bistro requests/  — Gitignored saved Bistro POST /offers bodies, for /tester (`request: <file name>`) and the BC/trsc-regression ingest tests.
    objectives/       — Gitignored approved plan/close files (PI<PI>-plan.json, PI<PI>-close.json) from /createobjectives and /systemdemo.
    risks/            — Gitignored editable risk drafts (PI<PI>-risks.md) from /createrisks.
    sprint review exports/ — Gitignored output folder of /exportsprintreview; Cowork picks the CSVs up from here automatically.
  temp/               — Gitignored scratch for large fetch/search output that is too big to read from the terminal; never use the project root or drafts/ for it. temp/nlt/ holds /nlt's cached schema, offers and samples.
  analysis-context/   — Gitignored screenshots (current + reference) supplied as context for the /analyse skill.
  attachment_cache/  — Gitignored cache of downloaded JIRA attachments, keyed by issue; populated by attachment_helper.py for /fetch and /fetchbacklog.
  tests/
    test_objectives_helper.py — Unit tests for objectives_helper.py (JIRA mocked)
    test_risks_helper.py — Unit tests for risks_helper.py (JIRA mocked)
    test_products.py  — Unit tests for products.py (no JIRA)
    test_draft_sync.py — Unit tests for draft_sync.py (JIRA faked)
    nlt_client.test.mjs — Unit tests for nlt_client.mjs (no NLT calls); run with `node --test "test 1/tests/nlt_client.test.mjs"`
    email_preview.test.mjs — Unit tests for email_preview.mjs (no staging calls); run with `node --test "test 1/tests/email_preview.test.mjs"`
    yopass_link.test.mjs — Unit tests for yopass_link.mjs (no Yopass calls); run with `node --test "test 1/tests/yopass_link.test.mjs"`
  main.py             — Legacy CLI entry point. Kept for reference.
  requirements.txt    — Pinned dependencies.
```

## Architecture rules
- One copy only: skills live in `.claude/skills/<name>/SKILL.md` and these instructions in this `CLAUDE.md`. Claude Code and Copilot (VS Code and CLI) both read both, so don't recreate `.github/skills/` or `.github/copilot-instructions.md`.
- The `tester` subagent exists as two user-level files outside this repo that must stay functionally in sync: `~/.claude/agents/tester.md` (Claude Code) and `~/.copilot/agents/tester.agent.md` (Copilot). Whenever either is edited (procedure, rules, report format, Playwright server args), apply the same change to the other in the same turn. Only the frontmatter (`memory`/`disallowedTools`/`model` vs `tools`/`mcp-servers` format) and shell syntax (bash vs PowerShell) may differ. Memory is shared: both use `~/.claude/agent-memory/tester/` (Claude via its built-in `memory: user`, Copilot by explicitly reading/writing the same folder), so notes learned by one agent benefit the other.

## Related projects
`../ui-macros/` (sibling folder, not part of this workspace root) is a separate Windows desktop-automation project — unrelated codebase and purpose. It used to keep a mouse-coordinate probe (`coord_finder.py`) here during early exploration; that file and the `pyautogui`/`keyboard`/`pygetwindow`/`opencv-python`/`Pillow` dependencies it needed have moved there. Don't factor that project's concerns into this one.

## Story Writing Conventions
Team conventions for what a well-formed story should contain, beyond what JIRA structurally requires. Both `/analyse` (checks input against these) and `/draft` (applies them when assembling content) reference this same list — it's the single source of truth for both skills; add new conventions here rather than duplicating them into either skill file.

Sections marked *(Bistro Connect only)* apply only to Bistro Connect stories; everything else applies to both products (see [Products](#products)). When adding a new convention, mark it if it's Bistro-specific.

### Description structure
The description is generally split into these sections, in this order. **Background, Design, and Technical Details are optional; Acceptance Criteria is expected:**
- **Background** *(optional)* — high-level business requirements, if necessary. The traditional agile format ("As a user, I want X, so that Y"), when available, belongs here as part of Background rather than as its own section.
- **Design** *(optional)* — when a design file (e.g. an Adobe XD share link) exists for the story, link it here (JIRA link markup: `[label|url]`) rather than folding it into Background or Technical Details. Point the developer at the design for the exact UI copy/text and layout instead of transcribing every string into the description; if a specific state shown in the design is referenced elsewhere in the description (e.g. an Acceptance Criteria bullet), name that state as labelled in the design (e.g. "the design's 'Success state'") so it's unambiguous which artboard to check. If a `/prototype`-built HTML mockup has been attached to the issue instead of (or alongside) an XD link, name the attached filename here too, so the developer knows which attachment to open.
- **Technical Details** *(optional)* — where to fetch data, data mapping to UI elements, requests to external systems (e.g. NLT), and similar implementation details. Present data mappings in JSON-like format.
- **Acceptance Criteria** — the acceptance criteria, inclusive of UI changes (see conventions below).

Leave an additional blank line between each section — not just between a heading and its content, but between one section's content and the next section's heading.

Section headings (`Background`, `Technical Details`, `Acceptance Criteria`, and the Acceptance Criteria sub-headings below) are written wrapped in JIRA's bold wiki markup — single asterisks, e.g. `*Background*` — not plain text, so they render bold in JIRA without a separate formatting step later. Applies wherever this content is assembled: `/draft`'s scratch file and any description text headed to `/create`/`update_issue`. Nothing adds them automatically, so write them wrapped yourself — including when converting a draft the user posted in plain text or Markdown.

Code/ASCII-diagram blocks are the opposite case: use plain markdown triple-backtick fences (` ``` `) in any reviewable draft `.md` file (e.g. `/draft`'s scratch file, or ad-hoc story drafts under `test 1/drafts/`), not JIRA's `{code}...{code}` wiki markup — `{code}` doesn't render in a plain `.md` viewer. Convert to `{code}` only at the point the text is actually pasted into `/create` or a JIRA description field.

### Acceptance criteria conventions
- **Included in the description** — not left as a separate field or omitted.
- **Split by kind, each in its own sub-section** — Functional Requirements, Error Handling, and Technical Requirements (only the sub-sections that actually apply) should each be broken out separately within Acceptance Criteria, rather than combined into a single criterion per UI element.
- **One requirement per bullet point/sentence** — each distinct requirement within a sub-section gets its own bullet (not numbered) or sentence; never combine more than one requirement into the same line.
- **Language should be simple and direct.**

### Terminology
Known application/system names, so they aren't mistaken for typos or dictation duplication during analysis:
- **Bistro Connect** — one of the applications this team supports.
- **ALP IL** — the other application this team supports (see [Products](#products)).

### Notification types *(Bistro Connect only)*
The application has four notification types: **success**, **info**, **warning**, **error**. When a story specifies feedback shown to the user (e.g. on save, on send success/failure), reference one of these rather than inventing different notification vocabulary — and check the "Feedback provided to the user" point of the Completeness lens below against this list.

### Guide tour conventions *(Bistro Connect only)*
When a story adds a guided-tour step for a new feature/addition, add it both as a new standalone sub-guide (so it's shown to every agent, including those who already completed the existing tour) and as a step within the existing relevant guided tour (for agents going through it for the first time) — both following the same "shown once" behaviour as the rest of these tours. This is the pattern used for the YouTube feature and for Bosys integration: Onboarding wizard updates for Angebot page.

### Completeness lens (used by `/analyse`, and by any ad-hoc/collaborative story drafting)
Apply this whenever drafting or analysing a story or requirements — not just when `/analyse` is explicitly invoked. When collaboratively drafting a story from raw input (see the flag-assumptions convention), run the draft through this list before presenting it, and fold any genuine gap found in alongside the other open questions/assumptions already being flagged — don't silently finalize a draft that has an unaddressed gap here.
Consider whether the following have been addressed:
- User flow, including error handling and edge cases
- Discoverability of the feature
- Feedback provided to the user, where applicable
- Data flow / data availability considerations — including what should happen when new data fields being introduced are partially or fully missing/null (e.g. hide the whole section, show partial data, fall back to something else?). Stories that introduce a new data-driven section/field often only describe the happy path and skip this — treat it as a gap to flag, not an edge case to skip.
- Potential component state issues
- Potential security issues arising from the requirements
- Completeness of examples — when a trigger condition, request payload, or data mapping is specified via one representative example (a single direction of interaction, a single field/parameter), check whether that example generalizes to the full realistic range (other directions, additional/combined parameters) or whether it actually is the complete rule — don't let an illustrative example silently stand in for the general case.
- Scope/ownership level of new data or settings — when a story introduces a new data association or setting (e.g. "link X to Y"), check whether the entity it's keyed against (agent, agency, office, hotel, etc.) is stated explicitly rather than left implicit. Skip this when the scope is genuinely unambiguous from context (e.g. a clearly personal, single-user draft).

### Code-grounding scope (used by `/analyse` and `/draft`) *(Bistro Connect only)*
The client/gateway code is Bistro Connect's, so this applies to Bistro Connect stories only; ALP IL stories get no code grounding until their repositories are added. When the client/gateway code is available (multi-root workspace open), use it only to:
- Verify whether the business/functional requirements as written are technically feasible against the current architecture/data model.
- Surface a technical limitation or dependency relevant to the story that the story doesn't already address (e.g. upstream data not yet available from an external system).

Never use code to produce implementation-level recommendations — which files, functions, classes, or migrations to change. Figuring that out is the developers' job at implementation time, not something the story or its analysis should prescribe. If the code confirms a requirement is already fully supported, no code-level detail needs to be surfaced at all.

Notes:
- When the user mentions a new convention, add it here as a bullet in the relevant subsection.
- `/analyse` flags gaps against this list in its feedback — except missing optional sections (Background, Technical Details), which are never flagged since they're optional by design. `/draft` applies this list when assembling content but never invents details to satisfy it — a gap that can't be filled from the actual source should surface as feedback, not fabricated text.
- Ad-hoc collaborative drafting (not through `/analyse`/`/draft`) applies the same list before presenting a draft, surfacing real gaps as open questions rather than fabricating an answer — same rule as `/draft`.
- **A ready draft story pasted by the user** (as opposed to high-level requirements for me to draft from) is always analysed with `/analyse` first, without being asked, and the revised draft is shown in chat only — never written to `item.md` or another file — before the usual explicit go and `/create`. The user gives the fields as plain lines (`issue:`, `epic:`/`feature:`, `component:`, `points:`) before the description; read them directly. If the user says to create it as is, skip the analysis. Drafting from high-level requirements (in chat, or in a separate file when asked) works as before.
- **Folding a gap directly into content vs. flagging it as a question**: fold it in only when the fix is mechanical/non-judgment — applying an already-established convention or an existing fallback pattern used elsewhere in the codebase/stories. Anything that actually requires a decision (exact wording, event granularity, scope) must stay an explicit open question instead, even if a plausible-looking default exists. Stay conservative here — a silently-folded assumption that turns out wrong is worse than an extra question, so bias toward flagging over guessing.

## Team members
Known team members and their JIRA usernames live in [team-members.md](.github/team-members.md) — gitignored and local-only, since the repo is public. Check it first to disambiguate `@name` mentions (`/comment`) and ad-hoc assignee requests (e.g. "assign this to X"); only fall back to `jira.search_users` for names not listed there. Add a row there whenever an ambiguous name gets resolved through other context. If the file is missing (e.g. fresh clone), skip straight to `search_users`.

## JIRA status mapping (internal enum)
This project's JIRA workflow statuses map to an internal status vocabulary the user thinks/talks in. Use this table whenever the user refers to an item by its internal status (e.g. "move this to on staging", "what's blocked right now"), and when reporting statuses back — translate JIRA's raw status name to the internal one so it matches how the user actually refers to it.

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

This table's row order is also the canonical status order — whenever a skill displays multiple issues, arrange them by this sequence (not JQL/JIRA return order).

Notes:
- This is specific to the `TRSC` project's workflow as configured today — if a differently-configured JIRA project is ever used with this tool, re-confirm the mapping rather than assuming it carries over.
- If a status is encountered that isn't in this table, ask the user what it should map to and add it here — don't guess or invent a mapping.
- **Where this applies**: only to `transition_issue(issue_key, transition_name)` in [jira_client.py](test%201/jira_client.py) — confirmed that every transition's action name matches its destination status name exactly (e.g. the transition named `'To Refine'` moves the issue to status `'To Refine'`), so translate the internal name to its JIRA name from this table and pass that straight through as `transition_name`.
  - `create_issue` has no `status` parameter by design — JIRA assigns the initial status from the project's workflow scheme; it can't be set at creation time.
  - `update_issue`'s `**fields` catch-all would technically accept a `status=` kwarg, but it would fail — JIRA doesn't support status changes via the field-update endpoint, only via workflow transitions. Never pass `status` to `update_issue`; use `transition_issue` instead.

## Dragon NaturallySpeaking compatibility
Applies to the chat+skills workflow (draft files, comments), and to any UI work if explicitly requested:
- All text inputs must be standard HTML inputs or textareas (Streamlit default — do not use custom JS widgets)
- Button labels must be short, unique, and pronounceable (e.g. "Parse", "Create", "Update")
- Avoid sliders, drag interactions, or non-standard controls

## Testing conventions
- Use `pytest`
- Mock `jira_client.jira` using `unittest.mock.patch` for any test touching JIRA logic
- Do not write tests that hit the real JIRA API
- Suggest updates to the existing tests, or to write new tests whenever any updates to the code would require that.
- After changing code that has tests, run them: `pytest` from `test 1`, and `node --test` on the matching file in `test 1/tests/` for the `.mjs` helpers. Fix the failures the change caused. Report any that remain or predate the change, with the output. If a test has to change because the behaviour changed on purpose, say so.

## Planned iterations
1. **Done, since removed** — Basic Streamlit UI: paste text, parse fields, create/update issues in JIRA
2. **Done** — Chat + skills workflow (`/comment`, `/draft`) now the primary way of working; superseded the need to actively develop the UI further for now
3. **Done** — AI analysis of story quality now happens via the `/analyse` skill (the chat agent itself), grounded in real code and screenshots; the old in-app `ai_client.py` integration (Azure OpenAI/Ollama) was removed as redundant — see Architecture rules
4. **Later** — Code repository context for analysis (file tree + relevant file injection)
5. **Done** — search/filter existing issues (`/search`) and recurring bulk fixVersion tagging for release notes (`/releasenotes`)
6. **Later** — Delete issue, other bulk operations beyond fixVersion tagging

## Environment variables (.env)
```
JIRA_URL=
JIRA_USER=
JIRA_API_TOKEN=
CONFLUENCE_JIRA_SERVER=      # Jira Legacy macro server name, for /systemdemo page lines
CONFLUENCE_JIRA_SERVER_ID=   # Jira Legacy macro server id, for /systemdemo page lines
SYSTEM_DEMOS_PI=             # current PI for /systemdemo, e.g. 26.4
SYSTEM_DEMOS_PAGE_URL=       # that PI's System Demos Confluence page; kept here because the repo is public
NLT_PLAYGROUND_URL=          # NLT playground (or its sign-in page) address, for /nlt; kept here because the repo is public
NLT_PLAYGROUND_USER=         # playground sign-in, for /nlt
NLT_PLAYGROUND_PASSWORD=
NLT_PRODUCT_LICENSEID=       # AMA-LEISURE-PRODUCTLICENSEID header, sent on every NLT request
NLT_PRODUCT_LICENSEEID=      # AMA-LEISURE-LICENSEEID header, sent on every NLT request
YOPASS_URL=                  # internal Yopass address, for yopass_link.mjs; kept here because the repo is public
```
