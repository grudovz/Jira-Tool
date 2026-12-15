"""
Creates the team's SAFe risks in LPDA for the /createrisks skill, in the pattern of the
PI 26.4 risks (e.g. LPDA-3356, LPDA-3305): issue type "Risk", component TRS, fixVersion
"LPDA - PI#<pi>", Severity, Probability, Agile Release Train "Leisure Train", one "relates to"
link to the epic, and a one-sentence description "Because <cause>, if <it fails>, we risk
<consequence>". A risk starts in status Open, assigned to the reporter; after the fields and
the link are set it moves to Owned and is assigned to its owner.

The draft is a Markdown file the user edits (test 1/drafts/risks/PI<pi>-risks.md):

    # PI 27.1 risks

    ## Short noun phrase naming the dependency
    - Epic: LPDA-1234 (the epic's summary)
    - Owner: jdoe (Jane Doe)
    - Probability: 2 - Medium
    - Severity: 3 - High

    Because ..., if ..., we risk ... by the end of the PI.

Usage:
    python risks_helper.py show LPDA-1 LPDA-2 ...         (read-only, prints JSON)
    python risks_helper.py create <draft.md> [--check]    (writes to JIRA; --check only validates)
"""
import argparse
import json
import re
import sys

from objectives_helper import fix_version

RISK_PROJECT = "LPDA"
RISK_TYPE = "Risk"
RISK_COMPONENT = "TRS"
SEVERITY_FIELD = "customfield_14912"
PROBABILITY_FIELD = "customfield_17700"
TRAIN_FIELD = "customfield_20203"  # Agile Release Train (SAFe)
TRAIN = "Leisure Train"
OWNED_STATUS = "Owned"
SEVERITIES = ("1 - Low", "2 - Medium", "3 - High", "4 - Critical")
PROBABILITIES = SEVERITIES + ("5 - Materialized",)
DRAFT_KEYS = ("epic", "owner", "probability", "severity")


def parse_draft(text: str) -> dict:
    """Reads a draft file: {"pi": "27.1", "risks": [{summary, epic, owner, probability, severity,
    description}]}. The "## " heading is the summary, the "- Key: value" lines are the fields
    (epic and owner keep only their first word), and the rest of the section is the description."""
    pi_match = re.search(r"^#\s+PI\s+(\d+\.\d+)\b", text, re.MULTILINE)
    risks = []
    for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        heading, _, body = section.partition("\n")
        risk = {"summary": heading.strip(), "description": ""}
        paragraph = []
        for line in body.splitlines():
            field = re.match(r"^\s*-\s*(\w+):\s*(.*?)\s*$", line)
            if field and field.group(1).lower() in DRAFT_KEYS:
                value = field.group(2)
                if field.group(1).lower() in ("epic", "owner"):
                    value = value.split()[0] if value else ""
                risk[field.group(1).lower()] = value
            elif line.strip():
                paragraph.append(line.strip())
        risk["description"] = " ".join(paragraph)
        risks.append(risk)
    return {"pi": pi_match.group(1) if pi_match else None, "risks": risks}


def risk_problems(risk: dict) -> list:
    """Checks one risk against the house style; returns readable problems."""
    problems = []
    if not risk.get("summary"):
        problems.append("summary is empty")
    if not re.fullmatch(r"LPDA-\d+", risk.get("epic") or ""):
        problems.append("epic must be an LPDA key, e.g. LPDA-1234")
    if not risk.get("owner"):
        problems.append("owner is missing")
    if risk.get("probability") not in PROBABILITIES:
        problems.append(f"probability must be one of {', '.join(PROBABILITIES)}")
    if risk.get("severity") not in SEVERITIES:
        problems.append(f"severity must be one of {', '.join(SEVERITIES)}")
    description = risk.get("description") or ""
    if not description.startswith("Because "):
        problems.append("description must start with 'Because '")
    elif ", if " not in description or ", we risk " not in description:
        problems.append("description must read 'Because <cause>, if <it fails>, we risk <consequence>'")
    return problems


def risk_fields(risk: dict, pi: str, reporter: str) -> dict:
    """JIRA create fields for one approved risk; the rest is set afterwards (see create)."""
    return {
        "project": RISK_PROJECT,
        "issuetype": {"name": RISK_TYPE},
        "summary": risk["summary"],
        "description": risk["description"],
        "components": [{"name": RISK_COMPONENT}],
        "reporter": {"name": reporter},
        "assignee": {"name": reporter},
        "fixVersions": [{"name": fix_version(pi)}],
    }


def _existing_risks(jira, epic_key: str, pi: str, summary: str) -> list:
    jql = (f'project = {RISK_PROJECT} AND issuetype = "{RISK_TYPE}" '
           f'AND fixVersion = "{fix_version(pi)}" AND issue in linkedIssues({epic_key})')
    return [i.key for i in jira.search_issues(jql, maxResults=50) if i.fields.summary == summary]


def show(keys: list) -> list:
    """Read-only: what the skill needs to draft a risk for an epic or objective."""
    from jira_client import jira

    result = []
    for key in keys:
        issue = jira.issue(key)
        f = issue.fields
        links = []
        for link in f.issuelinks:
            other = getattr(link, "outwardIssue", None) or getattr(link, "inwardIssue", None)
            links.append({"link": link.type.name, "key": other.key, "type": other.fields.issuetype.name,
                          "summary": other.fields.summary})
        result.append({"key": key, "type": f.issuetype.name, "status": f.status.name, "summary": f.summary,
                       "fix_versions": [v.name for v in f.fixVersions], "links": links,
                       "description": f.description})
    return result


def create(draft_path: str, check_only: bool = False) -> list:
    """Creates every risk in an approved draft file. Per risk: create as the token's user, set
    Severity, Probability and Agile Release Train, link the epic, move to Owned, assign the owner.
    Skips a risk whose summary already exists for this PI and epic. One failure doesn't stop the others."""
    from jira_client import issue_url, jira

    with open(draft_path, "r", encoding="utf-8") as f:
        draft = parse_draft(f.read())
    pi = draft["pi"]
    if not pi:
        raise ValueError("the draft needs a first line like '# PI 27.1 risks'")
    reporter = None if check_only else jira.myself()["name"]

    results = []
    for risk in draft["risks"]:
        label = {"summary": risk["summary"], "epic": risk.get("epic")}
        try:
            problems = risk_problems(risk)
            if not problems and risk["owner"]:
                try:
                    jira.user(risk["owner"])
                except Exception:
                    problems.append(f"owner '{risk['owner']}' is not a JIRA user name")
            if problems:
                results.append({**label, "status": "invalid", "problems": problems})
                continue
            if check_only:
                results.append({**label, "status": "ok"})
                continue
            existing = _existing_risks(jira, risk["epic"], pi, risk["summary"])
            if existing:
                results.append({**label, "status": "skipped", "existing": existing})
                continue
            issue = jira.create_issue(fields=risk_fields(risk, pi, reporter))
            issue.update(fields={SEVERITY_FIELD: {"value": risk["severity"]},
                                 PROBABILITY_FIELD: {"value": risk["probability"]},
                                 TRAIN_FIELD: [{"value": TRAIN}]})
            jira.create_issue_link("Relates", issue.key, risk["epic"])
            jira.transition_issue(issue, OWNED_STATUS)
            jira.assign_issue(issue.key, risk["owner"])
            results.append({**label, "status": "created", "key": issue.key, "url": issue_url(issue.key)})
        except Exception as e:
            results.append({**label, "status": "failed", "error": str(e)})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    show_cmd = commands.add_parser("show")
    show_cmd.add_argument("keys", nargs="+")
    create_cmd = commands.add_parser("create")
    create_cmd.add_argument("draft_file")
    create_cmd.add_argument("--check", action="store_true", help="validate the draft only, write nothing")
    args = parser.parse_args()

    output = show([k.upper() for k in args.keys]) if args.command == "show" else create(args.draft_file, args.check)
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
    print()
