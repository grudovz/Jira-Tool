---
name: sharesecret
description: 'Share a password, API key, token or other sensitive secret as a one-time Yopass link made with test 1/yopass_link.mjs, instead of putting the secret itself in JIRA, a Teams or channel message, a story, a draft file or chat text meant for someone else. Use when the user asks to share or send a password or credential, asks for a Yopass link, types /sharesecret, or whenever other work (a /comment, /copilotmessage, story or reply) would otherwise contain a secret.'
argument-hint: '[.env variable name, or the secret] [1h | 1d | 1w]'
---

# Share a Secret as a Yopass Link

## When to Use
- The user wants to give someone a password or other credential, or asks for a Yopass link — or types `/sharesecret`.
- **Standing rule, also without being asked:** any password, API key, token, client secret or other credential that would end up in something other people read (JIRA issue or comment, `/copilotmessage` draft, story, draft file, a reply meant to be forwarded) is replaced by a Yopass link made here. The secret itself never goes there.
- Not for secrets the user only needs for themselves on this laptop: those stay in `test 1/.env`.

## Procedure
1. **Find the secret's source**, in this order:
   - Already in `test 1/.env` (e.g. `MIDOCO_PASSWORD`) → `--env NAME`. Its value never appears in the chat. Check the variable name with `grep -o '^[A-Z_]*=' "test 1/.env"`, which lists names only; never print values.
   - Given by the user in the chat → write it to a file in `test 1/temp/` (gitignored) with the Write tool, pass `--file`, and delete the file straight after. Don't put it on the command line, where it would show in the shell history and the tool call.
   - Unclear which secret is meant → ask.
2. **Make the link** from `test 1` (needs `npm install` there once, for `openpgp`):
   ```bash
   node --use-system-ca yopass_link.mjs --env NAME            # default lifetime: 1 week
   node --use-system-ca yopass_link.mjs --file temp/secret.txt --expires 1d
   ```
   Lifetimes: `1h`, `1d`, `1w` (default). The link works once: it stops working after the first view, or at the end of its lifetime if nobody opens it.
3. **Use the link** where the secret would have gone, and say in one line which secret it holds and when it expires. Creating the link is approved in advance (only encrypted text leaves the laptop); posting or sending the text that contains it follows that skill's own rules.

## Notes
- One secret per link, so each recipient's link is used up only by them. Several recipients → one link each.
- A secret pasted into the chat stays in the chat history. When the user is about to paste one, suggest putting it in `test 1/.env` first.
- Never print, log or save the secret, and never put the Yopass host in a committed file: it's `YOPASS_URL` in `test 1/.env` (the repo is public).
- How it works: [yopass_link.mjs](../../../test%201/yopass_link.mjs) encrypts the secret with OpenPGP under a random key, like the Yopass page does, and sends only the encrypted text. The key exists only in the link, after the `#`, which browsers never send to the server.
