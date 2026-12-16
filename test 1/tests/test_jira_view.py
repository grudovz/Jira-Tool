from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

import pytest
import jira_view as jv
from jira_markup import to_markdown

URL = "https://jira.example/browse/"


def issue(key="TRSC-1", summary="A story", itype="Story", status="To Do", assignee="Jane Doe", epic="LPDA-3397",
          components=("Service center",), description="*Background*\n\nSome text", comments=(), attachments=()):
    return NS(key=key, fields=NS(
        summary=summary, issuetype=NS(name=itype), status=NS(name=status),
        assignee=NS(displayName=assignee) if assignee else None, customfield_10006=epic,
        components=[NS(name=c) for c in components], description=description,
        comment=NS(comments=[NS(author=NS(displayName=a), created=t, body=b) for a, t, b in comments]),
        attachment=[NS(filename=f) for f in attachments]))


def fake_client(issues=(), search_result=None, calls=None):
    by_key = {i.key: i for i in issues}

    def search_issues(jql, max_results=50):
        if calls is not None:
            calls.append(jql)
        return list(search_result if search_result is not None else issues)
    return NS(get_issue=lambda k: by_key[k], search_issues=search_issues,
              issue_url=lambda k: URL + k, DEFAULT_PROJECT="TRSC")


def test_status_map_matches_the_table_in_claude_md():
    claude = (Path(__file__).resolve().parents[2] / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
    start = claude.index("| JIRA status | Internal status |") + 2
    rows = []
    for line in claude[start:]:
        if not line.startswith("|"):
            break
        rows.append(tuple(cell.strip() for cell in line.strip("|").split("|")))
    assert list(jv.STATUS_MAP.items()) == rows


def test_condensed_line_has_values_only_in_fixed_order():
    assert jv.condensed_line(issue(components=("Service center", "Mail Service"))) == \
        "Story | to do | Jane Doe | LPDA-3397 | Service center, Mail Service"


def test_condensed_line_drops_empty_segments_and_flags_unmapped_status():
    i = issue(status="Rejected", assignee=None, epic=None, components=())
    assert jv.condensed_line(i) == "Story | Rejected (unmapped)"


def test_render_issue_sections_comments_newest_first_and_markdown():
    i = issue(comments=[("Old Author", "2026-12-01T10:00:00.000+0100", "first *comment*"),
                        ("New Author", "2026-12-02T09:00:00.000+0100", "second")],
              attachments=["a.png", "b.docx"])
    text = jv.render_issue(i, URL + "TRSC-1")
    assert text.startswith(f"**[TRSC-1]({URL}TRSC-1)** — A story\n\nStory | to do | Jane Doe | LPDA-3397 | Service center")
    assert to_markdown("*Background*\n\nSome text") in text
    assert text.index("**New Author**") < text.index("**Old Author**")
    assert to_markdown("first *comment*") in text
    assert text.endswith("**Attachments**\n\n- a.png\n- b.docx")


def test_render_issue_leaves_out_empty_sections():
    text = jv.render_issue(issue(description=None), URL + "TRSC-1")
    for heading in ("**Description**", "**Comments**", "**Attachments**"):
        assert heading not in text


def test_show_expands_bare_digits_with_the_default_project():
    with patch("jira_view._jira_client", return_value=fake_client([issue(key="TRSC-3008")])):
        assert jv.show(["3008"]).startswith(f"**[TRSC-3008]({URL}TRSC-3008)**")


def test_show_cache_prints_cached_lines_after_all_issues(tmp_path):
    f = tmp_path / "shot one.png"
    f.write_text("x")
    with patch("jira_view._jira_client", return_value=fake_client([issue(attachments=["shot one.png"])])), \
         patch("jira_view.cache_files", return_value=[{"filename": "shot one.png", "path": str(f)}]):
        text = jv.show(["TRSC-1"], cache=True)
    assert text.splitlines()[-1] == f"CACHED\tTRSC-1 attachment: shot one.png\t{f.resolve().as_uri()}"


def test_with_since_goes_before_order_by():
    jql = 'project = TRSC AND sprint is EMPTY ORDER BY created ASC'
    assert jv.with_since(jql, "2026/12/01 08:00") == \
        'project = TRSC AND sprint is EMPTY AND created >= "2026/12/01 08:00" ORDER BY created ASC'
    assert jv.with_since("project = TRSC", "2026/12/01 08:00") == 'project = TRSC AND created >= "2026/12/01 08:00"'
    assert jv.with_since(jql, None) == jql


def test_list_with_state_reads_last_run_and_saves_now(tmp_path):
    state = tmp_path / "state.json"
    state.write_text('{"last_run": "2026/12/01 08:00"}', encoding="utf-8")
    calls = []
    with patch("jira_view._jira_client", return_value=fake_client([issue()], calls=calls)):
        text = jv.list_issues("project = TRSC ORDER BY created ASC", str(state), now=jv.datetime(2026, 12, 16, 9, 5))
    assert calls == ['project = TRSC AND created >= "2026/12/01 08:00" ORDER BY created ASC']
    assert state.read_text(encoding="utf-8") == '{"last_run": "2026/12/16 09:05"}'
    assert text.startswith("1 issue\n\n**[TRSC-1]")


def test_list_without_state_file_has_no_time_filter_and_still_saves_on_zero_matches(tmp_path):
    state = tmp_path / "state.json"
    calls = []
    with patch("jira_view._jira_client", return_value=fake_client([], calls=calls)):
        assert jv.list_issues("project = TRSC", str(state), now=jv.datetime(2026, 12, 16, 9, 5)) == "No issues match."
    assert calls == ["project = TRSC"]
    assert state.exists()


def test_list_orders_by_canonical_status_keeping_jql_order_within_a_status():
    found = [issue(key="TRSC-1", status="Done"), issue(key="TRSC-2", status="To Do"),
             issue(key="TRSC-3", status="Weird"), issue(key="TRSC-4", status="To Do")]
    assert [i.key for i in jv.by_status(found)] == ["TRSC-2", "TRSC-4", "TRSC-1", "TRSC-3"]


def test_resolve_status_takes_internal_or_jira_names_in_any_case():
    assert jv.resolve_status("on staging") == "In Test"
    assert jv.resolve_status('"In Test"') == "In Test"
    assert jv.resolve_status("TEST FAILED") == "Verify"
    with pytest.raises(jv.ViewError):
        jv.resolve_status("shipped")


def test_search_jql_combines_only_the_given_criteria():
    assert jv.search_jql() == "project = TRSC"
    assert jv.search_jql("offer card", "jdoe", "on staging", True, 'component = "Service center"') == (
        'project = TRSC AND text ~ "offer card" AND assignee = "jdoe" AND status = "In Test" '
        'AND sprint in openSprints() AND (component = "Service center")')


def test_render_search_groups_by_status_then_epic_and_sorts_rows():
    found = [
        issue(key="TRSC-1000", itype="Bug", status="In Test", epic=None, summary="a | b"),
        issue(key="TRSC-998", itype="Task", status="In Test", epic=None, assignee=None),
        issue(key="TRSC-999", itype="Story", status="In Test", epic=None),
        issue(key="TRSC-5", itype="Spike", status="To Do", epic="LPDA-3397"),
        issue(key="TRSC-6", itype="Story", status="To Do", epic="LPDA-9999"),
        issue(key="TRSC-7", itype="Story", status="To Do", epic="LPDA-1777"),
    ]
    with patch("jira_view._jira_client", return_value=fake_client(found)):
        text = jv.render_search(found)
    lines = text.splitlines()
    assert lines.index('**"to do"**') < lines.index('**"on staging"**')
    # epics ascending by key, the alias name when there is one ("Israel" is LPDA-1777's first alias), no epic last
    order = [l for l in lines if l.startswith("*") and not l.startswith("**")]
    assert order == ["*Israel*", "*bistro enhancements*", "*LPDA-9999*", "*—*"]
    rows = [l.split(" | ")[0] for l in lines if l.startswith("| [")]
    assert rows == [f"| [TRSC-7]({URL}TRSC-7)", f"| [TRSC-5]({URL}TRSC-5)", f"| [TRSC-6]({URL}TRSC-6)",
                    f"| [TRSC-999]({URL}TRSC-999)", f"| [TRSC-1000]({URL}TRSC-1000)", f"| [TRSC-998]({URL}TRSC-998)"]
    assert "| a \\| b |" in text and "| Unassigned |" in text


def test_search_reports_zero_matches_with_the_jql():
    with patch("jira_view._jira_client", return_value=fake_client([])):
        assert jv.search(text="nothing") == 'JQL: project = TRSC AND text ~ "nothing"\n\nNo issues match.'


def test_list_product_options_use_products_py_before_order_by():
    from products import component_clause
    calls = []
    with patch("jira_view._jira_client", return_value=fake_client([], calls=calls)):
        jv.list_issues("project = TRSC ORDER BY key", exclude_product="ALP IL")
        jv.list_issues("project = TRSC", product="alp il")
    assert calls == [f"project = TRSC AND {component_clause('ALP IL', exclude=True)} ORDER BY key",
                     f"project = TRSC AND {component_clause('ALP IL')}"]
