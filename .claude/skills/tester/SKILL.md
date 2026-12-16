---
name: tester
description: 'Test a JIRA ticket''s acceptance criteria or expected results on Bistro staging by running the user-level `tester` subagent, which has its own headless Playwright browser that loads only for this skill. Show its pass/fail report. After the user''s feedback, attach the evidence screenshots, post the findings as a new JIRA comment and transition the ticket. Use when the user types /tester or asks to test, verify or check a ticket''s ACs on staging.'
argument-hint: '[issue key or number, plus optional focus notes]'
---

# Test a Ticket on Staging

## When to Use
- The user invokes `/tester <key>`, or asks to test, verify or check a ticket's ACs (or a bug's expected result) on staging.
- One ticket per run. For several tickets, run them one after another.

## Procedure
1. **Resolve the issue key:**
   - Accept a full key (e.g. `TRSC-2992`) or shorthand digits. Prefix digits with `DEFAULT_PROJECT` from [jira_client.py](../../../test%201/jira_client.py).
   - Never guess; ask if no key is given.
   - Pass anything else the user wrote (focus areas, setup hints, checks to skip) on to the agent.
   - Offers to test with go in the prompt as written: `request: <file name>` (a saved Bistro request in `test 1/drafts/bistro requests/`), `request:` plus pasted JSON, or `offer ID: <id>` plus `hotel-only NLT` or `package`, optionally with `add to existing: <customer offer>`. See [Supplying offers](#supplying-offers).
2. **Run the `tester` subagent in the foreground:** use the Agent tool (Copilot: the `task` tool with `agent_type: "tester"`, `mode: "sync"`) with `subagent_type: "tester"` and `run_in_background: false`, because the user is waiting and background results get lost. The prompt is the key plus the user's notes. The agent:
   - reads the ticket;
   - checks the fix is deployed on staging;
   - derives regression checks from the fix's diff;
   - tests in its own headless browser;
   - saves screenshots to `test 1/drafts/ac-verify/<KEY>/`;
   - returns a report. It never writes to JIRA.

   If the agent type isn't found, either `~/.claude/agents/tester.md` is missing or this chat started before it existed; the user needs a new chat. Don't fall back to testing in the main chat unless the user asks.
3. **Show the report.** The user can't see the agent's reply, so relay it in full: table, things noticed, for you to check, staging data changed. Register each screenshot via `add_artifact_or_reference` (`type: 'file'`, `isArtifact: true`, `label: "<KEY> evidence: <filename>"`, `uri` = its `file://` path) so it's clickable.
4. **Wait for the user's feedback.**
   - Don't ask before or during testing. The report states its judgement calls, and the user confirms them afterwards.
   - For follow-up checks (e.g. "re-check 3 at 375px"), use `SendMessage` to the same agent. It keeps its context, and its browser restarts logged in. Unlike the first run, a follow-up resumes the agent in the background, usually for 2 to 6 minutes. **Wait for it inside the same turn**: text written in a turn started by the completion notice never reached the user (TRSC-3023 and TRSC-2985: they had to ask each time). After `SendMessage`, poll the agent's output file with Bash until its last line is a final assistant message (the file is the path in the Agent result's task notice, under `.../tasks/<agentId>.output`; check every 20 to 30 seconds, `sleep` at most about 90 seconds per call), then relay the full report in the same format in that turn. If the agent is still running after about 8 minutes, say so and stop polling; the notice will still arrive later. Don't rely on the notice for the user to see the result.
5. **After the feedback, post to JIRA.** This has standing approval; don't confirm again.
   1. Attach every screenshot the report used, via `attach_file` in [jira_client.py](../../../test%201/jira_client.py).
   2. Post **one new comment** via `add_comment`, in the format below, with the user's corrections applied (changed verdicts, dropped items). Never edit an existing comment that embeds images.
   3. Transition per the user's verdict via `transition_issue`:
      - done or approved → `'Done'`
      - test failed → `'Verify'`
      - no clear verdict → post without transitioning, then ask. If someone else should verify too, offer to tag the ticket's reporter (`issue.fields.reporter.name`, as `[~name]`) in the comment.

   Write the calls into a temp script under `$TEMP`, because quotes and newlines break one-liners. Run it with the venv Python from `test 1`, then delete it.
6. **Confirm back:** the key (as a link from `issue_url(<KEY>)` in jira_client.py, printed by a script), the attachments, the comment posted and the new status.

## Supplying offers
When staging has no offer of the type a ticket needs, the user can hand the agent one to ingest through the gateway with the staging token. It files the offer under the customer "AUTO Tester".

| The user writes | The agent |
|---|---|
| `request: single room request` | Sends the saved body `test 1/drafts/bistro requests/single room request.json` as it is |
| `request:` + pasted `{"data": {...}}` JSON | Saves it to that folder as `<KEY> <type> request.json`, then sends it |
| `offer ID: <id> hotel-only NLT` (or `package`) | Builds a minimal request around the ID: 2 adults and a stated placeholder price, unless travellers or a price are given too |
| `add to existing: <customer offer id or last name>`, with any of the above | Adds the offer to that customer offer instead of the offers list |

- The folder is shared with the regression suite (`BC/trsc-regression`) and gitignored with the rest of `drafts/`.
- NLT IDs expire within about two days, sometimes hours. An expired offer comes back "not transferred": the agent marks the check Can't verify and asks for a fresh request rather than switching to a made-up offer.
- The agent checks that a request matches its file name and the ticket (type, multi-room, add to existing) before using it.

## Comment format (JIRA wiki markup)
```
h3. Test results on staging (<fe> / <gw>)
||#||Check||Result||Notes||
|1|<check>|(/) Pass|<notes>|
|2|<check>|(x) Fail|<notes>|
|3|<check>|(?) Can't verify|<notes>|

*Other things noticed*
* <item>

*Evidence (attached)*
!<file1>.png|thumbnail! !<file2>.png|thumbnail!

Moving to Done.
```
- `(/)`, `(x)` and `(?)` render as icons. Leave out "For you to check" items unless the user wants them recorded.
- **Markup traps in plain text:**
  - `+x+` underlines and `-x-` strikes through;
  - `~x~` and `^x^` become sub- and superscript;
  - `[x]` becomes a link and `{x}` a macro;
  - `|` breaks a table cell, and `*` turns text bold.

  Rephrase instead of escaping: "1.5 to 2.5 px" rather than "1.5-2.5 px", and "plus" rather than `+`.
- Never include the staging login URL or its token.

## Notes
- **Why the agent lives at user level:** it's `~/.claude/agents/tester.md`, not in this repo, because its Playwright MCP server is defined inline. The server starts with the agent and stops when the agent ends, so normal chats (editing tickets etc.) never load the browser or its ~5k tokens of tool definitions. Claude Code only loads inline MCP servers from a project's `.claude/agents/` if the folder is trusted, and SDK sessions don't count as trusted; user-level agents don't need trust.
- **Playwright setup:** Playwright MCP is installed at `~/.claude/tools/playwright-mcp/`, pinned and run with `node` rather than npx. `staging-login.js` in that folder logs each new tab into staging from `test 1/.env`, so the agent never sees the token, and closes the onboarding guide whenever it opens (`localStorage.keepGuideTour` switches that off for tickets about the guide). `--secrets` redacts the login URL from tool output.
- **Name:** the skill is `/tester`, not `/verify`, because "Verify" is the JIRA status for test failed.
- **Agent scope:** the agent may change staging data freely, and the report lists what changed. Production and JIRA are out of scope for it.
- **Copilot:** the same agent exists as `~/.copilot/agents/tester.agent.md` (Copilot's custom-agent format). Its `mcp-servers` block only works in the Copilot CLI; VS Code ignores it, so the same Playwright server is also registered in `~/.copilot/mcp-config.json` (not `%APPDATA%\Code\User\mcp.json`, which is now empty) and the agent reaches it via `tools: playwright/*`. Keep the args in all three places identical, including `--image-responses omit` so images stay out of the agent's context; it views a saved screenshot with `view` only when it must judge something visually. Run it with the `task` tool and `agent_type: "tester"`, in the foreground. Keep it in sync with `~/.claude/agents/tester.md`. It is only picked up by a chat started after the file was created; if `tester` isn't an available agent type, tell the user to start a new chat. Don't fall back to testing in the main chat unless the user asks.
