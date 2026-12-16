# Story Writing Conventions

Team conventions for what a well-formed story should contain, beyond what JIRA structurally requires. This file is the single source of truth for them. `/analyse` checks input against them, `/draft` and `/create` apply them, `/prototype` and `/nlt` refer to them, and so does drafting or revising a story in plain chat without a skill (see "Story writing" in [CLAUDE.md](../../CLAUDE.md#story-writing)). Add new conventions here rather than duplicating them into a skill file or `CLAUDE.md`.

Sections marked *(Bistro Connect only)* apply only to Bistro Connect stories; everything else applies to both products (see [Products](../../CLAUDE.md#products)). When adding a new convention, mark it if it's Bistro-specific.

## Description structure
The description is generally split into these sections, in this order. **Background, Design, and Technical Details are optional; Acceptance Criteria is expected:**
- **Background** *(optional)* — high-level business requirements, if necessary. The traditional agile format ("As a user, I want X, so that Y"), when available, belongs here as part of Background rather than as its own section.
- **Design** *(optional)* — when a design file (e.g. an Adobe XD share link) exists for the story, link it here (JIRA link markup: `[label|url]`) rather than folding it into Background or Technical Details. Point the developer at the design for the exact UI copy/text and layout instead of transcribing every string into the description; if a specific state shown in the design is referenced elsewhere in the description (e.g. an Acceptance Criteria bullet), name that state as labelled in the design (e.g. "the design's 'Success state'") so it's unambiguous which artboard to check. If a `/prototype`-built HTML mockup has been attached to the issue instead of (or alongside) an XD link, name the attached filename here too, so the developer knows which attachment to open.
- **Technical Details** *(optional)* — where to fetch data, data mapping to UI elements, requests to external systems (e.g. NLT), and similar implementation details. Present data mappings in JSON-like format.
- **Acceptance Criteria** — the acceptance criteria, inclusive of UI changes (see conventions below).

Leave an additional blank line between each section — not just between a heading and its content, but between one section's content and the next section's heading.

Section headings (`Background`, `Technical Details`, `Acceptance Criteria`, and the Acceptance Criteria sub-headings below) are written wrapped in JIRA's bold wiki markup — single asterisks, e.g. `*Background*` — not plain text, so they render bold in JIRA without a separate formatting step later. Applies wherever this content is assembled: `/draft`'s scratch file and any description text headed to `/create`/`update_issue`. Nothing adds them automatically, so write them wrapped yourself — including when converting a draft the user posted in plain text or Markdown.

Code/ASCII-diagram blocks are the opposite case: use plain markdown triple-backtick fences (` ``` `) in any reviewable draft `.md` file (e.g. `/draft`'s scratch file, or ad-hoc story drafts under `test 1/drafts/`), not JIRA's `{code}...{code}` wiki markup — `{code}` doesn't render in a plain `.md` viewer. Convert to `{code}` only at the point the text is actually pasted into `/create` or a JIRA description field.

## Acceptance criteria conventions
- **Included in the description** — not left as a separate field or omitted.
- **Split by kind, each in its own sub-section** — Functional Requirements, Error Handling, and Technical Requirements (only the sub-sections that actually apply) should each be broken out separately within Acceptance Criteria, rather than combined into a single criterion per UI element.
- **One requirement per bullet point/sentence** — each distinct requirement within a sub-section gets its own bullet (not numbered) or sentence; never combine more than one requirement into the same line.
- **Language should be simple and direct.**

## Terminology
Known application/system names, so they aren't mistaken for typos or dictation duplication during analysis:
- **Bistro Connect** — one of the applications this team supports.
- **ALP IL** — the other application this team supports (see [Products](../../CLAUDE.md#products)).

## Notification types *(Bistro Connect only)*
The application has four notification types: **success**, **info**, **warning**, **error**. When a story specifies feedback shown to the user (e.g. on save, on send success/failure), reference one of these rather than inventing different notification vocabulary — and check the "Feedback provided to the user" point of the Completeness lens below against this list.

## Guide tour conventions *(Bistro Connect only)*
When a story adds a guided-tour step for a new feature/addition, add it both as a new standalone sub-guide (so it's shown to every agent, including those who already completed the existing tour) and as a step within the existing relevant guided tour (for agents going through it for the first time) — both following the same "shown once" behaviour as the rest of these tours. This is the pattern used for the YouTube feature and for Bosys integration: Onboarding wizard updates for Angebot page.

## Completeness lens (used by `/analyse`, and by any ad-hoc/collaborative story drafting)
Apply this whenever drafting or analysing a story or requirements — not just when `/analyse` is explicitly invoked. When collaboratively drafting a story from raw input, run the draft through this list before presenting it, and fold any genuine gap found in alongside the other open questions/assumptions already being flagged — don't silently finalize a draft that has an unaddressed gap here.
Consider whether the following have been addressed:
- User flow, including error handling and edge cases
- Discoverability of the feature
- Feedback provided to the user, where applicable
- Data flow / data availability considerations — including what should happen when new data fields being introduced are partially or fully missing/null (e.g. hide the whole section, show partial data, fall back to something else?). Stories that introduce a new data-driven section/field often only describe the happy path and skip this — treat it as a gap to flag, not an edge case to skip.
- Potential component state issues
- Potential security issues arising from the requirements
- Completeness of examples — when a trigger condition, request payload, or data mapping is specified via one representative example (a single direction of interaction, a single field/parameter), check whether that example generalizes to the full realistic range (other directions, additional/combined parameters) or whether it actually is the complete rule — don't let an illustrative example silently stand in for the general case.
- Scope/ownership level of new data or settings — when a story introduces a new data association or setting (e.g. "link X to Y"), check whether the entity it's keyed against (agent, agency, office, hotel, etc.) is stated explicitly rather than left implicit. Skip this when the scope is genuinely unambiguous from context (e.g. a clearly personal, single-user draft).

## Code-grounding scope (used by `/analyse` and `/draft`) *(Bistro Connect only)*
The client/gateway code is Bistro Connect's, so this applies to Bistro Connect stories only; ALP IL stories get no code grounding until their repositories are added. When the client/gateway code is available (multi-root workspace open), use it only to:
- Verify whether the business/functional requirements as written are technically feasible against the current architecture/data model.
- Surface a technical limitation or dependency relevant to the story that the story doesn't already address (e.g. upstream data not yet available from an external system).

Never use code to produce implementation-level recommendations — which files, functions, classes, or migrations to change. Figuring that out is the developers' job at implementation time, not something the story or its analysis should prescribe. If the code confirms a requirement is already fully supported, no code-level detail needs to be surfaced at all.

## Notes
- When the user mentions a new convention, add it here as a bullet in the relevant section.
- `/analyse` flags gaps against this list in its feedback — except missing optional sections (Background, Technical Details), which are never flagged since they're optional by design. `/draft` applies this list when assembling content but never invents details to satisfy it — a gap that can't be filled from the actual source should surface as feedback, not fabricated text.
- Ad-hoc collaborative drafting (not through `/analyse`/`/draft`) applies the same list before presenting a draft, surfacing real gaps as open questions rather than fabricating an answer — same rule as `/draft`.
- **Folding a gap directly into content vs. flagging it as a question**: fold it in only when the fix is mechanical/non-judgment — applying an already-established convention or an existing fallback pattern used elsewhere in the codebase/stories. Anything that actually requires a decision (exact wording, event granularity, scope) must stay an explicit open question instead, even if a plausible-looking default exists. Stay conservative here — a silently-folded assumption that turns out wrong is worse than an extra question, so bias toward flagging over guessing.
