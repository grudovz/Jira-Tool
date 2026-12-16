---
name: copilotmessage
description: 'Draft one or more short messages for other people, either channel posts (title + body) or Teams messages to a person or group (body only), in chat, then, once approved, write them to the fixed file test 1/drafts/copilot-message.md for Copilot Cowork to send, because the team chat integration does not work from VS Code. The file carries instructions and the request history, so the user only has to point Cowork at it. Use when the user asks to write/draft a message, post or question for the team, another team or a person, "copilot message", or types /copilotmessage.'
argument-hint: '[channel post or Teams message] [who it is for] [stories / what to say or ask]'
---

# Write Messages for Copilot Cowork

## When to Use
- The user wants a message for other people (e.g. questions for the Bistro team about a story, a note to a colleague) and will have Copilot Cowork send it, since the team chat can't be reached from VS Code.
- The user dictates, so the skill may be called "copilot message", "co-work message" and similar. Treat all of these as this skill.
- A message that is only a JIRA comment is `/comment`, not this.

## Message types
The user says which type each message is:
- **Channel post** — has a **title** (bold first line) and a body.
- **Teams message** — to a person or a group, has a body only, no title.

The body is the same for both. If the user doesn't say which type, or who it is for, ask before drafting. A request can mix types and can contain several messages.

## Body format
In this order, each as its own paragraph:
1. **Greeting** — `Hi <name or team>,` (for example `Hi Bistro team,` or `Hi Giuseppe,`).
2. **Context** — what it is about, with any JIRA story as a link: `[TRSC-1234](<issue_url>)`. Get the URL by printing `issue_url(key)` from [jira_client.py](../../../test%201/jira_client.py) in a script; never type it by hand.
3. **Detail** — only what the reader needs to answer or act. Inline code for field names, a code block for short payload snippets.
4. **Question(s) or request** — what we want back, bold-labelled: `**Question:** ...` for one, or `**Questions:**` followed by a bullet list for several. A message can ask more than one question; keep related questions together and only split into separate messages when the topics differ or the user asks. If a story has no explicit open question, derive it from the discussion and say so in chat so the user can check it.
5. **Closing** — `Thanks!`

For a channel post, the title is `**TRSC-1234: <short topic or question>**` when it concerns one story, otherwise a short descriptive line.

General rules:
- English, friendly, short, unless the user asks otherwise.
- Don't put offer links, link codes, tokens, hosts or large payloads in a message unless the user asks.
- Don't invent facts. Every claim must come from the story, the comments or the code already looked at in this session.

## Procedure
1. **Gather the content**: from the user's request, the stories involved (show them with `python jira_view.py show <KEY>` if they haven't been seen in this session) and the conversation so far.
2. **Draft the messages in chat first**, rendered as real Markdown with a `---` between messages, each labelled with its type and destination. List any assumption (e.g. a derived question). Wait for the user's approval or edits; don't write the file before that.
3. **Write `test 1/drafts/copilot-message.md`** (fixed filename, gitignored, overwritten each time) with the structure in "File structure" below. If the file exists, read it first: keep its `History` and extend it, and keep an unchanged, already sent message marked `already sent, do not resend`. Keep at most the 3 most recent already sent messages (their `Request` entries, their `Messages` sections and their `History` lines) and drop older ones; messages still to send are always kept, and a replaced message loses its old version.
4. **Register the file** via `add_artifact_or_reference` (`type: 'file'`, `isArtifact: true`) pointing at it.
5. **Tell the user** what the file now contains: how many messages, their types, which are new or changed, and that they only have to point Cowork at the file.
6. Cowork marks the messages it sent as sent in the file itself. When the user says a message has been sent by other means, answered or changed, update its status and add a `History` line. An answer from the recipients belongs in the JIRA story (`/comment` or an update), not in this file.

## File structure
```
# Message for Copilot Cowork

## Instructions for Copilot Cowork
<fixed text, below>

## Request
- Messages:
  1. <channel post | Teams message> to <destination> — <TRSC-1234: topic or short summary> — <status>
  2. ...

## History
- <YYYY-MM-DD>: <what happened or changed, one line>

## Messages

---

### Message 1: channel post in <channel name>

**<title>**

<body>

---

### Message 2: Teams message to <person or group>

<body>
```
The `###` heading line only labels the message for Cowork; it is not part of the text to send. Status values: `to send`, `changed since the last send, to send again` (say what changed), `already sent, do not resend`.

Fixed text for "Instructions for Copilot Cowork" (keep it in every file, adjust only if the user asks):
> This file was written by the user's coding assistant for you to send. Read the whole file, then send each message under "Messages" separately. The "###" heading above each message says its type and where it goes; it is not part of the text. A channel post goes to the named channel: its bold first line is the post title and the rest is the post text. A Teams message goes to the named person or group as a normal message with no title; the whole text is the body. If the channel, person or group is unknown, ask the user before sending. Keep the links, the bold text, the bullet lists, the inline code and the code blocks as written, and keep an empty line between every paragraph (after "Hi ...,", before the question(s) and before "Thanks!"). Don't change the wording. Only send messages whose status is "to send" or "changed since the last send, to send again"; skip "already sent, do not resend". If anything is unclear, ask the user before sending. Afterwards, tell the user which messages you sent and which you skipped, and update this file: in the "Request" list change the status of each message you sent to "already sent, do not resend", and add a line to "History" with today's date saying which messages you sent and where. Change nothing else in the file.

## Notes
- The file is the only hand-over. Anything Cowork needs to know about the request (destinations, earlier sends, changes) goes in `Request` and `History`, so the user doesn't have to explain it again in Cowork's chat.
- The file is local scratch in `test 1/drafts/` (gitignored). The skill file itself contains no hosts or channel names, because this repository is public.
- Never send anything yourself; this skill only prepares the text.
