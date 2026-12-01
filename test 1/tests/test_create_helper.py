from bug_parser import DEFAULT_APP_VERSION
from create_helper import prepare_issue
from epic_aliases import EPIC_ALIASES


def test_fields_are_parsed_and_description_is_kept_verbatim():
    raw = "Add export button\nepic: LPDA-3396\ncomponent: ALP IL - Operation\npoints: 3\n\n*Background*\n\nSome context."
    result = prepare_issue(raw)
    assert result["summary"] == "Add export button"
    assert result["epic_link"] == "LPDA-3396"
    assert result["component"] == "ALP IL - Operation"
    assert result["story_points"] == 3
    assert result["description"] == "*Background*\n\nSome context."
    assert result["bug_format_applied"] is None


def test_epic_alias_is_resolved_to_its_key():
    alias, key = next(iter(EPIC_ALIASES.items()))
    assert prepare_issue(f"Summary\nepic: {alias}\nDescription.")["epic_link"] == key


def test_text_is_not_capitalized_or_reformatted():
    description = (
        "{code}\nfoo\n{code}\n\n{{apps}} is read\n\n[~zgrudov] please check\n\n"
        "!screenshot.png!\n\nh3. heading\n\nbackground"
    )
    result = prepare_issue("fix login bug\n" + description)
    assert result["summary"] == "fix login bug"
    assert result["description"] == description


def test_bug_description_is_reformatted():
    raw = "Login fails\nissue: Bug\nSteps\nOpen the page\nClick login\n\nThe user is logged in."
    result = prepare_issue(raw)
    assert result["bug_format_applied"] is True
    assert result["description"] == (
        f"Tested in version: {DEFAULT_APP_VERSION}\n\n"
        "*Steps*\n\n1) Open the page\n2) Click login\n\n"
        "*Expected result:*\n\nThe user is logged in."
    )


def test_bug_description_in_another_shape_is_left_as_parsed():
    result = prepare_issue("Login fails\nissue: Bug\nit just breaks")
    assert result["bug_format_applied"] is False
    assert result["description"] == "it just breaks"
