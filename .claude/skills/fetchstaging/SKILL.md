---
name: fetchstaging
description: 'Fetch every TRSC issue on staging (status "In Test") in the current/active sprint, and display each in full /fetch-style detail (condensed metadata line, description, comments, attachments). Excludes ALP IL components by default since ALP IL is a separate product with its own release notes run; pass "ALP IL" to scope to only those components instead. Use when the user asks to fetch/list/show what is on staging right now to test, or types /fetchstaging or says "fetch staging".'
argument-hint: '[ALP IL]'
---

# Fetch Staging Issues (Current Sprint)

## When to Use
- The user wants full detail on every issue currently on staging in the active sprint, to test — not a single known key (`/fetch`) and not a generic filtered compact list (`/search`)
- Phrases like "fetch staging", "what's on staging right now", "show me everything to test in the current sprint", or `/fetchstaging`
- `"fetch staging ALP IL"` scopes to ALP IL components only (see Product scope below); otherwise ALP IL is excluded

## Product scope
Same as `/releasenotes`: the ALP IL components are `PRODUCTS["ALP IL"]` in [products.py](../../../test%201/products.py), turned into JQL with `component_clause`:
- **Default scope** (no product named in the request): exclude ALP IL — `component_clause("ALP IL", exclude=True)`.
- **`ALP IL` named explicitly** in the request: scope to ALP IL only — `component_clause("ALP IL")`.

## Procedure
1. **Build the JQL** and run it with `search_issues` in [jira_client.py](../../../test%201/jira_client.py):
   ```
   'project = TRSC AND status = "In Test" AND sprint in openSprints() AND ' + component_clause('ALP IL', exclude=True)
   ```
   (drop `exclude=True` when ALP IL scope was requested)
   ```
   python -c "from jira_client import search_issues; from products import component_clause; issues = search_issues(<JQL>, max_results=200); ..."
   ```
   `search_issues` fetches full fields by default (no `fields=` restriction), so `description`, `comment`, and `attachment` are already present on each result — no per-issue re-fetch needed.
2. **Zero matches** → say so plainly, not as an error.
3. **Display each matched issue**, one after another, exactly as [`/fetch`](../fetch/SKILL.md) does (its steps 3, 5 and 6: linked key and summary, the condensed metadata line, description, comments newest first, attachments, empty fields left out, wiki markup converted to Markdown). Two differences:
   - Status always reads "on staging", since that's the filter.
   - Attachments are listed by filename only, not downloaded or registered as links: a run usually covers many issues, so it isn't worth the extra JIRA calls and the clutter in the artifacts panel.

## Notes
- Read-only — only ever calls `search_issues`; never updates, comments on, or transitions any issue.

