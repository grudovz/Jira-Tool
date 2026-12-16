import hashlib
from types import SimpleNamespace as NS
from unittest.mock import patch

import pytest
import jira_edit as je

LIVE = "h2. Background\r\n\r\nOld text here.\r\n\r\nh2. Acceptance Criteria\r\n* one\r\n* two"
EDITS = """<<<<<<< OLD
Old text here.
=======
New text here.
Second line.
>>>>>>> NEW
<<<<<<< OLD
* two
=======
* two
* three
>>>>>>> NEW
"""


class FakeJira:
    """get_issue returns the stored text; update_issue stores what was sent (optionally altered)."""

    def __init__(self, description=LIVE, alter=None):
        self.description, self.writes, self.alter = description, [], alter

    def client(self):
        return NS(get_issue=lambda key: NS(key=key, fields=NS(description=self.description, summary="S")),
                  update_issue=self.update)

    def update(self, key, **fields):
        self.writes.append(fields)
        value = fields["description"]
        self.description = self.alter(value) if self.alter else value


def test_text_hash_is_the_first_12_hex_digits_of_sha256_of_the_raw_text():
    assert je.text_hash(LIVE) == hashlib.sha256(LIVE.encode("utf-8")).hexdigest()[:12]


def test_parse_edits_reads_multi_line_blocks():
    assert je.parse_edits(EDITS) == [("Old text here.", "New text here.\nSecond line."), ("* two", "* two\n* three")]


@pytest.mark.parametrize("bad, message", [
    ("<<<<<<< OLD\n=======\nx\n>>>>>>> NEW\n", "empty"),
    ("<<<<<<< OLD\na\n=======\nb\n", "not closed"),
    ("stray text\n", "outside"),
    ("", "no edit blocks"),
])
def test_parse_edits_rejects_bad_files(bad, message):
    with pytest.raises(je.EditError, match=message):
        je.parse_edits(bad)


def test_apply_edits_needs_exactly_one_match_each():
    assert je.apply_edits("a b c", [("b", "B")]) == "a B c"
    with pytest.raises(je.EditError, match="edit 1: the OLD text matches 0 times"):
        je.apply_edits("a b c", [("x", "y")])
    with pytest.raises(je.EditError, match="edit 2: the OLD text matches 2 times"):
        je.apply_edits("a b a", [("b", "c"), ("a", "z")])


def test_dry_run_shows_hash_and_diff_and_writes_nothing():
    fake = FakeJira()
    with patch("jira_edit._jira_client", return_value=fake.client()):
        out = je.replace("TRSC-1", EDITS)
    assert fake.writes == []
    assert f"live hash {je.text_hash(LIVE)}" in out
    assert "-Old text here.\n+New text here.\n+Second line." in out
    assert out.endswith(f"--apply --expect {je.text_hash(LIVE)}")


def test_apply_refuses_without_or_with_a_stale_hash():
    fake = FakeJira()
    with patch("jira_edit._jira_client", return_value=fake.client()):
        with pytest.raises(je.EditError, match="needs --expect"):
            je.replace("TRSC-1", EDITS, apply=True)
        with pytest.raises(je.EditError, match="changed since the dry run"):
            je.replace("TRSC-1", EDITS, apply=True, expect="000000000000")
    assert fake.writes == []


def test_apply_keeps_crlf_and_verifies_the_read_back():
    fake = FakeJira()
    with patch("jira_edit._jira_client", return_value=fake.client()):
        out = je.replace("TRSC-1", EDITS, apply=True, expect=je.text_hash(LIVE))
    sent = fake.writes[0]["description"]
    assert sent == ("h2. Background\r\n\r\nNew text here.\r\nSecond line.\r\n\r\nh2. Acceptance Criteria\r\n"
                    "* one\r\n* two\r\n* three")
    assert "verified" in out


def test_apply_reports_a_read_back_that_differs():
    fake = FakeJira(alter=lambda v: v.replace("Second line.", "Second LINE."))
    with patch("jira_edit._jira_client", return_value=fake.client()):
        with pytest.raises(je.EditError, match="differs from what was sent"):
            je.replace("TRSC-1", EDITS, apply=True, expect=je.text_hash(LIVE))


def test_edits_that_change_nothing_say_so():
    with patch("jira_edit._jira_client", return_value=FakeJira().client()):
        assert je.replace("TRSC-1", "<<<<<<< OLD\n* one\n=======\n* one\n>>>>>>> NEW\n").endswith("change nothing.")


def test_raw_reports_hash_and_line_endings_and_lf_text():
    with patch("jira_edit._jira_client", return_value=FakeJira().client()):
        out = je.raw("TRSC-1")
    assert out.startswith(f"TRSC-1 description: hash {je.text_hash(LIVE)}, CRLF line endings, 7 lines\n\n")
    assert out.endswith(LIVE.replace("\r\n", "\n"))


def _history(hid, created, author, *items):
    return NS(id=str(hid), created=created, author=NS(displayName=author),
              items=[NS(field=f, fromString=a, toString=b) for f, a, b in items])


ISSUE = NS(key="TRSC-1", fields=NS(created="2026-11-01T09:00:00.000+0100", reporter=NS(displayName="Ann")),
           changelog=NS(histories=[
               _history(12, "2026-12-03T10:00:00.000+0100", "Bob", ("status", "To Do", "In Progress")),
               _history(11, "2026-12-02T08:30:00.000+0100", "Ann", ("description", "a\r\nb", "a\r\nc"), ("Sprint", None, "26.4-3")),
           ]))


def test_history_entries_oldest_first_with_field_and_date_filters():
    entries = je.history_entries(ISSUE)
    assert [(e["author"], e["field"]) for e in entries] == [("Ann", "description"), ("Ann", "Sprint"), ("Bob", "status")]
    assert [e["field"] for e in je.history_entries(ISSUE, fields=["STATUS"])] == ["status"]
    assert [e["field"] for e in je.history_entries(ISSUE, since="2026-12-03")] == ["status"]


def test_render_changelog_diffs_text_fields_and_shows_other_changes_as_from_to():
    out = je.render_changelog(ISSUE, je.history_entries(ISSUE))
    assert out.startswith("TRSC-1: created 2026-11-01 09:00 by Ann; 3 changes")
    assert "2026-12-02 08:30 — Ann — description" in out and "-b\n+c" in out
    assert "  (empty) → 26.4-3" in out and "  To Do → In Progress" in out
    full = je.render_changelog(ISSUE, je.history_entries(ISSUE, fields=["description"]), full=True)
    assert full.endswith("description\na\nc")
