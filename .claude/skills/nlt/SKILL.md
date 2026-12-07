---
name: nlt
description: 'Find out what NLT (the Amadeus Leisure GraphQL API that Bistro Connect gets offers from) can return: whether a field exists, what fields an object (tour operator, accommodation, package offer, ...) or a request has, and what live data actually comes back across tour operators. Also compares that with what the gateway maps today. Signs in headlessly with the credentials in test 1/.env, gets fresh offer IDs itself, and only runs read-only requests. Use when the user asks "is X available in NLT", "what does NLT return for Y", "check this mapping", or types /nlt.'
argument-hint: '[field, object or request to look up] [offer ID, optional]'
---

# Look up fields and live data in NLT

## When to Use
- A proposed change or new field needs data from NLT and the mapping can't be read from the code: "is the tour operator's address available?", "what does NLT have about accommodations?", "what comes back in the offer check?", "check this mapping".
- Typically while drafting or analysing a Bistro Connect story (`/analyse`, `/draft`), or when another session has open questions about NLT data.

## Setup
- Helper: [nlt_client.mjs](../../../test%201/nlt_client.mjs). Run it with Node and the Windows certificate store: `node --use-system-ca "test 1/nlt_client.mjs" <command>` (Python's `requests` fails on the corporate certificate chain). Unit tests: [nlt_client.test.mjs](../../../test%201/tests/nlt_client.test.mjs), `node --test "test 1/tests/nlt_client.test.mjs"`.
- Credentials and licence IDs: `NLT_PLAYGROUND_URL`, `NLT_PLAYGROUND_USER`, `NLT_PLAYGROUND_PASSWORD`, `NLT_PRODUCT_LICENSEID`, `NLT_PRODUCT_LICENSEEID` in `test 1/.env`. The helper signs in through the playground's login page (no MFA) and sends both licence headers on every request. No browser needed.
- Output goes to `test 1/temp/nlt/` (gitignored): the cached schema, `offers.json`, `sample-*.json` and any query files you write.

| Command | What it gives |
|---|---|
| `schema [--refresh]` | Downloads the live schema; cached 7 days. Refresh when a field seems missing. |
| `find <regex> [--desc]` | Types and fields whose name (or with `--desc`, description) matches |
| `type <Type> ...` | A type's fields with descriptions, and which fields return it |
| `paths <Type>` | Routes from a Query/Mutation root field down to the type |
| `select <Type> [--depth N]` | Selection set of every field of a type (default depth 3), to paste into a query |
| `offers [--type package\|hotel] [--brand A,B] [--from D] [--to D] [--per-brand N]` | Fresh bookable offers for 2 adults, one per tour operator by default, dates 60–100 days ahead; saved to `offers.json` |
| `run <query.graphql> [vars.json]` | One request, full JSON |
| `sample <query.graphql>` | Runs a query with `$offerId` (and `$offerType`, if declared) once per saved offer; prints each field's value per tour operator |

## Rules
- **Read-only.** NLT here is production. The helper refuses every mutation except `ALLOWED_MUTATIONS` (today only `checkBookingOfferAnonymous`, the availability and price check Bistro already runs). Never add a mutation that books, changes, cancels or pays. Add another check only after the user agrees it's read-only.
- **Never print** the credentials, cookies or the NLT hosts. Keep them out of chat, files and commits (the repo is public).
- **Always show the final queries** in the answer, with their variables, so the user can rerun them in the playground. Offer IDs are hundreds of characters long, so write `<fresh offer ID>` instead of pasting one.
- **Fresh offer IDs:** get them with `offers` unless the user gives a specific offer. Package and hotel-only offers are separate searches (`--type`) and can return different data. Sample the one the story is about, or both if unsure.
- **The playground editor is optional.** Save a query there only when the user asks. If the browser tab isn't signed in, ask the user to sign in; never type the password into the browser.

## Procedure

### 1. Is field X available?
1. `find` with a few name variants (`address|street|postal`), then `--desc` if nothing obvious turns up.
2. `type` on the candidate types to read descriptions and nullability.
3. `paths` to the type that holds the field. Prefer a route Bistro already calls: the gateway's requests are the `.graphql` files in `src/graph-queries/` (see step 4 of the mapping check).
4. Build a query from that route. For offer data, start from [offer-check.graphql](offer-check.graphql); for search data, query `packageOffers` / `accommodationOffers` directly.
5. `offers` (across tour operators), then `sample` the query. Report per tour operator whether the field is filled, `null`, empty `""`, or the request failed.

### 2. What does NLT have about an object (tour operator, accommodation, ...)?
1. `find` the object's types; `type` each to get fields and descriptions; `paths` to see where it can be fetched from (search, offer check, booking).
2. `select <Type> --depth 2` (or 3) gives a query body with everything. Put it on a route from step 1, then `sample` it.
3. Report the fields grouped by sub-object, marking which ones came back filled in the sample.

### 3. What does a request return?
1. For a request Bistro already makes, take its query from the gateway (`git show origin/staging:src/graph-queries/<Name>.graphql`) and run it as is, with fresh variables. For "everything this request could return", replace its selection with `select <ReturnType>`.
2. `sample` (offer-based requests) or `run` (others), and report what came back.

### 4. Check a mapping (what the gateway takes from NLT today)
The gateway source is read-only; use `git grep <pattern> origin/staging` and `git show origin/staging:<path>` in `Desktop/projects/BC/trsc.service-center-gateway` (`git fetch` first).
1. Which NLT fields the gateway asks for: `src/graph-queries/*.graphql`.
2. Where each one ends up in the gateway's response: grep the NLT field name in `src/services` and `src/interfaces` (excluding `src/generated`).
3. If the user asks what the UI shows, grep that response property in the client (`Desktop/projects/BC/trsc.service-center-client`, same `origin/staging` rule).
4. Compare with the live sample: fields NLT has but the gateway doesn't request, fields requested but empty in practice, and mismatches in names or formats.
Report mappings as data mappings (NLT path → gateway/UI field), in JSON-like form when it's going into a story's Technical Details. Don't recommend which files or functions to change (see [Code-grounding scope](../../../CLAUDE.md#story-writing-conventions)).

## Output
Answer in chat:
- **Short answer** first: available or not, and where.
- **Field paths** as a table (information → path).
- **Live sample** per tour operator: filled / empty `""` / `null`. Say how many offers and operators were sampled; a small sample shows the field works, not that it's always filled.
- **Points for the story**: empty strings vs `null`, fields that differ between operators, malformed data, package vs hotel differences. These feed the [Completeness lens](../../../CLAUDE.md#completeness-lens-used-by-analyse-and-by-any-ad-hoccollaborative-story-drafting) (missing-data handling).
- **Queries used**, with variables.
- Schema facts you didn't confirm live (e.g. a booking-only route) are marked as not tested.
