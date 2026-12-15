from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from risks_helper import create, parse_draft, risk_fields, risk_problems, show

DRAFT = """# PI 27.1 risks

## Mid-office integration readiness
- Epic: LPDA-3267 (Enhancements: Mid Office Integration)
- Owner: jdoe (Jane Doe)
- Probability: 2 - Medium
- Severity: 3 - High

Because we depend on the Bosys and Midoco APIs, if integration issues arise, we risk that we cannot
complete the integrations by the end of the PI.

## HolidayCheck needs the monorepo
- Epic: LPDA-3397
- Owner: asmith
- Probability: 3 - High
- Severity: 2 - Medium

Because we need the monorepo infrastructure, if the migration is not done, we risk not delivering it.
"""

GOOD = {"summary": "Bosys platform integration", "epic": "LPDA-3267", "owner": "jdoe",
        "probability": "2 - Medium", "severity": "3 - High",
        "description": "Because we depend on an API, if it fails, we risk being late."}


def _draft_file(tmp_path, text=DRAFT):
    path = tmp_path / "risks.md"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_parse_draft_reads_pi_fields_and_wrapped_description():
    draft = parse_draft(DRAFT)
    assert draft["pi"] == "27.1"
    first, second = draft["risks"]
    assert first["summary"] == "Mid-office integration readiness"
    assert first["epic"] == "LPDA-3267" and first["owner"] == "jdoe"
    assert first["probability"] == "2 - Medium" and first["severity"] == "3 - High"
    assert first["description"].startswith("Because we depend") and first["description"].endswith("end of the PI.")
    assert "\n" not in first["description"]
    assert second["epic"] == "LPDA-3397" and second["owner"] == "asmith"


def test_parse_draft_without_pi_heading():
    assert parse_draft("## A\n- Epic: LPDA-1\n\nBecause x")["pi"] is None


def test_risk_problems_accepts_the_pattern():
    assert risk_problems(GOOD) == []


@pytest.mark.parametrize("change, expected", [
    ({"summary": ""}, "summary is empty"),
    ({"epic": "TRSC-1"}, "epic must be an LPDA key"),
    ({"owner": ""}, "owner is missing"),
    ({"probability": "Low"}, "probability must be one of"),
    ({"severity": "5 - Materialized"}, "severity must be one of"),
    ({"description": "We risk being late."}, "must start with 'Because '"),
    ({"description": "Because of an API we risk being late."}, "must read 'Because"),
])
def test_risk_problems_flags_style_breaks(change, expected):
    problems = risk_problems({**GOOD, **change})
    assert len(problems) == 1 and expected in problems[0]


def test_risk_fields():
    fields = risk_fields(GOOD, "27.1", "jdoe")
    assert fields["issuetype"] == {"name": "Risk"}
    assert fields["components"] == [{"name": "TRS"}]
    assert fields["reporter"] == fields["assignee"] == {"name": "jdoe"}
    assert fields["fixVersions"] == [{"name": "LPDA - PI#27.1"}]


def test_create_runs_the_steps_in_order(tmp_path):
    with patch("jira_client.jira") as jira:
        jira.search_issues.return_value = []
        jira.myself.return_value = {"name": "jdoe"}
        jira.create_issue.return_value.key = "LPDA-900"
        results = create(_draft_file(tmp_path))
    assert [r["status"] for r in results] == ["created", "created"]
    issue = jira.create_issue.return_value
    assert issue.update.call_args_list[0].kwargs["fields"] == {
        "customfield_14912": {"value": "3 - High"}, "customfield_17700": {"value": "2 - Medium"},
        "customfield_20203": [{"value": "Leisure Train"}]}
    jira.create_issue_link.assert_any_call("Relates", "LPDA-900", "LPDA-3267")
    jira.transition_issue.assert_any_call(issue, "Owned")
    jira.assign_issue.assert_any_call("LPDA-900", "jdoe")
    calls = [c[0] for c in jira.method_calls if c[0] in ("create_issue_link", "transition_issue", "assign_issue")]
    assert calls[:3] == ["create_issue_link", "transition_issue", "assign_issue"]


def test_create_skips_a_risk_that_already_exists(tmp_path):
    existing = SimpleNamespace(key="LPDA-800", fields=SimpleNamespace(summary="Mid-office integration readiness"))
    other = SimpleNamespace(key="LPDA-801", fields=SimpleNamespace(summary="Something else"))
    with patch("jira_client.jira") as jira:
        jira.search_issues.return_value = [existing, other]
        jira.create_issue.return_value.key = "LPDA-900"
        results = create(_draft_file(tmp_path))
    assert results[0] == {"summary": "Mid-office integration readiness", "epic": "LPDA-3267",
                          "status": "skipped", "existing": ["LPDA-800"]}
    assert results[1]["status"] == "created"
    assert "issuetype = \"Risk\"" in jira.search_issues.call_args.args[0]


def test_create_refuses_an_unknown_owner(tmp_path):
    with patch("jira_client.jira") as jira:
        jira.user.side_effect = Exception("404")
        results = create(_draft_file(tmp_path))
    assert results[0]["status"] == "invalid" and "not a JIRA user name" in results[0]["problems"][0]
    jira.create_issue.assert_not_called()


def test_create_check_only_writes_nothing(tmp_path):
    with patch("jira_client.jira") as jira:
        results = create(_draft_file(tmp_path), check_only=True)
    assert [r["status"] for r in results] == ["ok", "ok"]
    jira.create_issue.assert_not_called()
    jira.myself.assert_not_called()


def test_create_carries_on_after_a_failure(tmp_path):
    with patch("jira_client.jira") as jira:
        jira.search_issues.return_value = []
        jira.myself.return_value = {"name": "jdoe"}
        second = MagicMock(key="LPDA-901")
        jira.create_issue.side_effect = [Exception("400 Bad Request"), second]
        results = create(_draft_file(tmp_path))
    assert [r["status"] for r in results] == ["failed", "created"]


def test_create_needs_the_pi_in_the_draft(tmp_path):
    with patch("jira_client.jira"), pytest.raises(ValueError):
        create(_draft_file(tmp_path, DRAFT.replace("# PI 27.1 risks", "# Risks")))


def test_show_lists_the_linked_epic():
    epic = SimpleNamespace(key="LPDA-3397", fields=SimpleNamespace(issuetype=SimpleNamespace(name="Epic"),
                                                                    summary="General Enhancements"))
    link = SimpleNamespace(type=SimpleNamespace(name="Relates"), outwardIssue=epic)
    issue = SimpleNamespace(fields=SimpleNamespace(
        issuetype=SimpleNamespace(name="PI Objective"), status=SimpleNamespace(name="Open"),
        summary="[PRD] Integrate HolidayCheck", fixVersions=[SimpleNamespace(name="LPDA - PI#27.1")],
        issuelinks=[link], description="We will ..."))
    with patch("jira_client.jira") as jira:
        jira.issue.return_value = issue
        result = show(["LPDA-3561"])
    assert result[0]["links"] == [{"link": "Relates", "key": "LPDA-3397", "type": "Epic",
                                   "summary": "General Enhancements"}]
    assert result[0]["fix_versions"] == ["LPDA - PI#27.1"]
