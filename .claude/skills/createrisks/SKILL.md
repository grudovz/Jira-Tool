---
name: createrisks
description: 'Create SAFe risks in JIRA (project LPDA, issue type Risk, component TRS) for epics or PI objectives the user names, in the pattern of the earlier PI risks: "Because <cause>, if <it fails>, we risk <consequence>", Severity, Probability, one "relates to" link to the epic, status Owned and the owner the user names, via risks_helper.py. Use when the user asks to create, raise or draft a risk for an epic or objective, or types /createrisks. Writes the draft to an editable .md file and waits for approval before creating anything.'
argument-hint: '<PI, e.g. 27.1> <epic or objective key> <owner> [what the risk is about] ...'
---

# Create Risks

## When to Use
- The user names the epics or PI objectives that need a risk, and who owns each, and asks to create the risks, or types `/createrisks`
- Inputs, from the request or asked for if missing:
  1. **PI** — e.g. `27.1` (fixVersion becomes `LPDA - PI#27.1`)
  2. **Epic or objective** per risk. An objective key (`LPDA-3561`) is resolved to the epic it is linked to; the risk is linked to the epic, like the earlier ones. A split epic has several objectives: ask whether the risk should be linked to the objective too if that matters
  3. **Owner** per risk — a person the user names. Resolve them with `.github/team-members.md` first, then `search_users`; confirm the JIRA username when it is ambiguous and add the row to the team list
  4. **What the risk is about** — the user usually gives the cause or dependency. Don't invent facts: use what they said, the epic/objective and its description
- **Probability and severity are the skill's call**, not the user's, unless they give them. Pick them, and state the one-line reason for each in chat so the user can overrule

## Conventions (from the PI 26.4 risks, e.g. LPDA-3304, LPDA-3305, LPDA-3355, LPDA-3356, LPDA-3357)
- Issue type **Risk** in **LPDA**, component **TRS**, reporter **the user** (the JIRA account of the token in `.env`), fixVersion `LPDA - PI#<PI>`, Agile Release Train `Leisure Train`
- Exactly one **relates to** link, to its epic
- **Summary**: a short noun phrase naming the dependency, e.g. `OpenShift environment readiness`, `Bosys platform integration`
- **Description**: one sentence, `Because <the dependency or cause>, if <it is not met or goes wrong>, we risk <consequence, usually not delivering by the end of the PI / iteration N>`. Examples:
  - `Because we depend on the Bosys API and this is our first integration with this third-party supplier, if significant integration issues arise along with slow support from their side, we risk that we cannot complete the integration by the end of the PI.`
  - `Because we need the search criteria from Bistro for each offer by the end of the second sprint, if it is not complete in time by then, we risk not being able to deliver this feature by the end of the PI.`
- **Severity**: `1 - Low`, `2 - Medium`, `3 - High`, `4 - Critical` — how much of the epic is lost if the risk happens (a nice-to-have objective is lower than a committed one). **Probability**: the same scale plus `5 - Materialized` — how likely it is, given what is known (a first integration with a new third party, or a dependency the team already treats as uncertain, is higher). The 26.4 risks used Low to Medium for probability and Medium to High for severity
- Lifecycle: a risk is created Open and assigned to the user, then moved to **Owned** and assigned to the owner (what the earlier ones went through); the helper does this. Later states (Mitigated, Accepted, Resolved, Archived) are not part of this skill

## Procedure
1. **Look up the epic or objective** (read-only) with [risks_helper.py](../../../test%201/risks_helper.py):
   ```powershell
   cd "test 1"
   .\.venv\Scripts\python.exe risks_helper.py show <KEY> <KEY> ...
   ```
   It prints type, status, summary, fix versions, links (with the linked epic) and description. Use it to find the epic of an objective and to ground the risk in what the epic/objective promises
2. **Write the draft to `test 1/drafts/risks/PI<PI>-risks.md`** and tell the user it is there to edit. If the file exists, read it first (the user may have edited it) and add to it rather than overwriting. One section per risk:
   ```markdown
   # PI 27.1 risks

   ## Short noun phrase naming the dependency
   - Epic: LPDA-1234 (the epic's summary)
   - Owner: jdoe (Jane Doe)
   - Probability: 2 - Medium
   - Severity: 3 - High

   Because ..., if ..., we risk ... by the end of the PI.
   ```
   The `## ` heading is the summary, the lines under it are the fields (the first word of Epic and Owner is used: the key, the JIRA user name), and the paragraph is the description, which may wrap over lines. Link the epic with `issue_url(<KEY>)` from jira_client.py, printed by the script, when showing it in chat
3. **Check the draft** without writing anything:
   ```powershell
   .\.venv\Scripts\python.exe risks_helper.py create "drafts/risks/PI<PI>-risks.md" --check
   ```
   Each risk comes back `ok` or `invalid` with the problems (description pattern, severity/probability values, epic key, owner not a JIRA user name). Fix the problems in the file
4. **Show the draft in chat** as one table — Epic (linked, with its summary), Summary, Owner, Probability, Severity, Description — with the reason for each probability and severity, and anything to decide underneath (an epic that is Done, an existing risk for that epic that might already cover it: search `project = LPDA AND issuetype = Risk AND issue in linkedIssues(<epic>)` and mention them). **Always wait for the user's explicit go-ahead.** Never create in the same turn the draft is first shown. When they come back, re-read the draft file: their edits win over the chat table
5. **Create**:
   ```powershell
   .\.venv\Scripts\python.exe risks_helper.py create "drafts/risks/PI<PI>-risks.md"
   ```
   Per risk it re-checks the draft, skips a risk whose summary already exists for this PI and epic (`skipped`), otherwise creates it, sets Severity, Probability and the release train, links the epic, moves it to Owned and assigns the owner (`created`). One failure doesn't stop the others (`failed`, with the JIRA error: the risk may exist half-set; check the key in the message or search for it before re-running)
6. **Report back**: a table of created risks (key linked, epic, owner, probability, severity, summary), then any skipped, invalid or failed ones

## Notes
- The writes are `create_issue`, an update of three fields, `create_issue_link`, a transition and an assignment, all inside `risks_helper.py create`; `show` and `create --check` are read-only. Do not touch `jira_client.py`.
- No auto-create mode: risks are visible to the whole program, so this always pauses for approval.
- Never put secrets or internal hosts into a risk.
