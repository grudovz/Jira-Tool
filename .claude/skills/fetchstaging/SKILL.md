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
Same as `/releasenotes`: the ALP IL components are `PRODUCTS["ALP IL"]` in [products.py](../../../test%201/products.py), which `jira_view.py` turns into JQL:
- **Default scope** (no product named in the request): exclude ALP IL — `--exclude-product "ALP IL"`.
- **`ALP IL` named explicitly** in the request: scope to ALP IL only — `--product "ALP IL"`.

## Procedure
1. **List the issues** with [jira_view.py](../../../test%201/jira_view.py), and relay its Markdown in chat as is:
   ```
   python jira_view.py list --jql 'project = TRSC AND status = "In Test" AND sprint in openSprints()' --exclude-product "ALP IL"
   ```
   (`--product "ALP IL"` instead when ALP IL scope was requested)
   It prints each issue in `/fetch`'s format (see [What jira_view.py prints](../fetch/SKILL.md#what-jira_viewpy-prints)); status always reads "on staging" here, since that's the filter. Zero matches print "No issues match.": say so plainly, not as an error.
2. **No `--cache`**: attachments are listed by filename only, not downloaded or registered as links. A run usually covers many issues, so it isn't worth the extra JIRA calls and the clutter in the artifacts panel.

## Notes
- Read-only — it only reads, through `jira_view.py`; never updates, comments on, or transitions any issue.

