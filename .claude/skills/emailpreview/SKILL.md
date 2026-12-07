---
name: emailpreview
description: 'Render the real Bistro Connect offer emails (templates Kompakt, Kompakt Extra, Detail) from staging and open them in the browser, so a story, analysis or prototype about the email templates is based on what the emails actually look like instead of a screenshot. Uses the gateway preview route, which asks the Mail service to render real staging offers; nothing is sent. Use when the user asks to see, check or change an email template, or types /emailpreview; other skills (/analyse, /prototype, /draft) use it whenever a story touches the email templates.'
argument-hint: '[template: compact | compactextra | detailed] [number of offers or offer IDs]'
---

# Preview the Email Templates

## When to Use
- A story, analysis or prototype is about the content or layout of the offer emails: new fields, new buttons, changed wording, a different number of offers. Look at the real email first, before asking the user for a screenshot.
- The user asks "what does the email look like with 6 offers", "show me the Detail template", or types `/emailpreview`.
- Other skills point here: `/analyse` and `/draft` (to check the story against the real email), `/prototype` (to base the mockup on the real email HTML), `/tester` (to see the email an AC refers to).

## What this is
The gateway route `POST customer/preview` asks the external Mail service to render a template for real offers on staging and returns the HTML. The helper [email_preview.mjs](../../../test%201/email_preview.mjs) calls it for the three templates, with a chosen number of offers, and saves one HTML file per template and offer count. Nothing is sent, and no customer, offer or agent data is created or changed.

The three templates and their IDs (the names are the ones in the app's dropdown):
- `compact` → "Kompakt" (`ServiceCenterOffersCompact`)
- `compactextra` → "Kompakt Extra" (`ServiceCenterOffersCompactExtra`)
- `detailed` → "Detail" (`ServiceCenterOffersNew1`)

"Angebot kompakt" and "Angebot Detail" are print formats, not email templates.

## Procedure
1. **Decide what to render**: which templates (default all three) and how many offers. A customer can have at most 10 offers. Pick the counts from the story, for example 2 and 6 for a rule that depends on "five or more". If the story needs particular data (a hotel without a location, a flight offer), list the offers first and pass their IDs.
2. **Run the helper** from the repository root, with the system certificates (the corporate root is only in the Windows store):
   ```bash
   MSYS_NO_PATHCONV=1 node --use-system-ca "test 1/email_preview.mjs" --offers 2,6
   MSYS_NO_PATHCONV=1 node --use-system-ca "test 1/email_preview.mjs" --list
   MSYS_NO_PATHCONV=1 node --use-system-ca "test 1/email_preview.mjs" --templates detailed --offer-ids <id1>,<id2>
   ```
   It prints only file names and counts. Files go to `test 1/drafts/mockups/email-previews/<TemplateId>-<n>-offers.html` (or `-custom.html`); staging-hosted images are saved next to them in `assets/`. Existing files with the same name are overwritten.
3. **Open the file in the browser** with the browser tools (they are deferred: load `openBrowserPage`, `navigatePage` and `screenshotPage` with ToolSearch first). Use a `file:///` URL. If a page for an earlier render is already open, navigate it instead of opening a new one.
4. **Look at the part the story is about.** Take a screenshot of the relevant region, not the whole page. The emails are responsive: for the mobile layout narrow the viewport to about 400 px, and restore it afterwards.
5. **Report what you see in chat**: what the template does today, in relation to the request. Don't invent anything the render doesn't show.
6. **If a prototype is needed**, start from the saved real HTML (copy it, then edit the changed part) instead of rebuilding it. The emails are table-based with inline styles, so the prototype keeps the real structure. Save it as `test 1/drafts/mockups/<name>.html`, and flag every changed or guessed element as `/prototype` requires.

## Limits
- **Fonts:** the email's web fonts don't always load from a local file, so some text shows in a fallback font. Layout, content and colours are right; font details are approximate.
- **Data:** the offers are whatever staging holds. Say so when a screenshot depends on them.
- **Agency data:** the agent, agency logo, texts and colours come from the staging agent and agency that the helper picks (the first agent with an email, or `--agent`).
- **Template source:** the template itself lives in the Mail service, not in our repositories, so the HTML is the only way to see it. A change to the template is made there.

## Rules
- Never print, save or commit the login link, the staging host or the token (see the Bistro staging notes in the user-level instructions). The helper reads the link from `test 1/.env` and removes the host from the saved HTML. If you run anything else that may print them, pipe it through `BC/trsc-regression/scripts/redact.mjs`.
- Never use the routes that send or create (`POST customer`, `/email/send`). Only the preview route is used.
- `test 1/drafts/` is gitignored; the previews are scratch and must not be attached to JIRA or committed unless the user asks, and then only after checking the file for the staging host.
