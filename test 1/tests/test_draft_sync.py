import copy
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import draft_sync as ds

BR = " \\\\ "  # JIRA's forced line break

SAMPLE = """# Draft title

Intro text.

---

## Story 1 — TRSC-100

First story
epic: LPDA-1
component: Comp A

*Background*

Some text.

```
1. step one
2. step two
```

```json
{"a": 1}
```

*Open questions*

- **Q:** Is it ready?
  **A:**
- **Q:** Who owns it?
  **A:** The platform team.
  Second line of the answer.

---

## Story 2 — New thing

Second story
issue: Bug
epic: bug fixing
component: Comp B
points: ~3

*Background*

Text two.

---

## Resolved

- **Q:** Old?
  **A:** Answered.
"""

STORY_1_JIRA = (
    "*Background*\n\nSome text.\n\n{code}\n1. step one\n2. step two\n{code}\n\n{code:json}\n{\"a\": 1}\n{code}\n\n"
    "*Open questions*\n\n"
    "* *Q:* Is it ready?" + BR + "*A:*\n"
    "* *Q:* Who owns it?" + BR + "*A:* The platform team." + BR + "Second line of the answer."
)


# ---------- conversions ----------

def test_md_to_jira_converts_fences_and_questions():
    body = ds.parse_draft(SAMPLE)[0].description_md
    assert ds.md_to_jira(body) == STORY_1_JIRA


def test_jira_to_md_reverses_the_conversion():
    body = ds.parse_draft(SAMPLE)[0].description_md
    assert ds.jira_to_md(ds.md_to_jira(body)) == body


def test_answers_typed_in_jira_come_back_in_the_file_format():
    jira = "* *Q:* Is it ready?" + BR + "*A:* Yes," + BR + "next sprint."
    assert ds.jira_to_md(jira) == "- **Q:** Is it ready?\n  **A:** Yes,\n  next sprint."


def test_jira_bullets_without_the_answer_marker_stay_as_they_are():
    text = "* *Q:* A new question typed in JIRA\n* *[Partner]* Another style of question"
    assert ds.jira_to_md(text) == text
    assert ds.md_to_jira(text) == text


def test_question_bullets_re_serialised_by_the_jira_editor_are_still_converted():
    spaced = " * *Q:* Is it ready?" + BR + "*A:* Yes"
    broken = "* *Q:* Is it ready?\\\\\n*A:* Yes"
    expected = "- **Q:** Is it ready?\n  **A:** Yes"
    assert ds.jira_to_md(spaced) == expected
    assert ds.jira_to_md(broken) == expected


def test_code_macros_with_parameters_are_left_alone():
    text = "{code:title=Example|borderStyle=solid}\nx = 1\n{code}"
    assert ds.jira_to_md(text) == text


# ---------- parsing ----------

def test_parse_draft_finds_the_stories_and_their_fields():
    first, second = ds.parse_draft(SAMPLE)
    assert (first.number, first.key, first.summary) == (1, "TRSC-100", "First story")
    assert first.fields == {"epic": "LPDA-1", "component": "Comp A"}
    assert (second.number, second.key, second.heading_rest) == (2, None, "New thing")
    assert second.fields == {"issue_type": "Bug", "epic": "bug fixing", "component": "Comp B", "points": "~3"}


def test_parse_draft_description_excludes_fields_and_trailing_separator():
    first, second = ds.parse_draft(SAMPLE)
    lines = SAMPLE.split("\n")
    assert lines[first.desc_start] == "*Background*"
    assert first.description_md.endswith("  Second line of the answer.")
    assert second.description_md == "*Background*\n\nText two."


def test_parse_draft_ignores_sections_that_are_not_stories():
    assert [s.number for s in ds.parse_draft(SAMPLE)] == [1, 2]


@pytest.mark.parametrize("heading,key,rest", [
    ("## Story 1 — TRSC-3094", "TRSC-3094", "TRSC-3094"),
    ("## Story 2 — API connection", None, "API connection"),
    ("## Story 3 — TRSC-3001 (REVISED)", "TRSC-3001", "TRSC-3001 (REVISED)"),
    ("## Story 4", None, ""),
])
def test_parse_draft_heading_variants(heading, key, rest):
    story = ds.parse_draft(f"{heading}\n\nSummary\nepic: LPDA-1\n\nBody\n")[0]
    assert (story.key, story.heading_rest) == (key, rest)


@pytest.mark.parametrize("file,live,base,expected", [
    (("s", "a"), ("s", "a"), None, "in-sync"),
    (("s", "a"), ("s", "b"), None, "differs"),
    (("s", "a"), ("s", "a"), ("s", "x"), "in-sync"),
    (("s", "b"), ("s", "a"), ("s", "a"), "file-ahead"),
    (("s", "a"), ("s", "b"), ("s", "a"), "jira-ahead"),
    (("s", "b"), ("s", "c"), ("s", "a"), "conflict"),
    (("t", "a"), ("s", "a"), ("s", "a"), "file-ahead"),
])
def test_classify(file, live, base, expected):
    assert ds.classify(file, live, base) == expected


def test_read_and_write_keep_the_files_line_endings(tmp_path):
    p = tmp_path / "crlf.md"
    p.write_bytes(b"one\r\ntwo\r\n")
    text, eol = ds.read_text(p)
    assert (text, eol) == ("one\ntwo\n", "\r\n")
    ds.write_text(p, text, eol)
    assert p.read_bytes() == b"one\r\ntwo\r\n"


# ---------- a fake JIRA for the commands ----------

class FakeJira:
    def __init__(self):
        self.issues = {}
        self.writes = []
        self.created = []
        self.history_id = 0
        self.create_budget = None  # how many creations succeed before JIRA starts refusing (None = no limit)

    def add(self, key, summary, description):
        self.issues[key] = {"key": key, "summary": summary, "description": description, "comments": [], "history": []}

    def fetch(self, key):
        return copy.deepcopy(self.issues[key])

    def _record(self, key, field, author):
        self.history_id += 1
        self.issues[key]["history"].append({
            "id": self.history_id, "author": author, "created": "2026-12-10T09:00:00.000+0200",
            "items": [{"field": field, "from": "", "to": ""}],
        })

    def edit(self, key, summary=None, description=None, author="Colleague"):
        if summary is not None:
            self.issues[key]["summary"] = summary
            self._record(key, "summary", author)
        if description is not None:
            self.issues[key]["description"] = description
            self._record(key, "description", author)

    def comment(self, key, comment_id, author, body):
        self.issues[key]["comments"].append(
            {"id": comment_id, "author": author, "created": "2026-12-10T10:00:00.000+0200", "body": body})

    def write(self, key, **fields):
        self.writes.append((key, dict(fields)))
        if "fields" in fields:
            self.issues[key]["components"] = [c["name"] for c in fields["fields"]["components"]]
            return
        self.edit(key, author="Me", **fields)

    def make(self, **fields):
        if self.create_budget is not None:
            if self.create_budget <= 0:
                raise RuntimeError("JIRA says no")
            self.create_budget -= 1
        key = f"TRSC-{200 + len(self.created)}"
        self.created.append(fields)
        self.add(key, fields["summary"], fields["description"])
        return key


@pytest.fixture
def world(tmp_path, monkeypatch):
    jira = FakeJira()
    monkeypatch.setattr(ds, "fetch_issue", jira.fetch)
    monkeypatch.setattr(ds, "write_issue", jira.write)
    monkeypatch.setattr(ds, "make_issue", jira.make)
    draft = tmp_path / "draft.md"
    draft.write_bytes(SAMPLE.encode("utf-8"))
    summary, description = ds.story_content(ds.parse_draft(SAMPLE)[0])
    jira.add("TRSC-100", summary, description)
    return SimpleNamespace(jira=jira, draft=draft, dir=tmp_path)


def edit_file(world, old, new):
    world.draft.write_bytes(world.draft.read_bytes().decode("utf-8").replace(old, new).encode("utf-8"))


def story1_description():
    return ds.story_content(ds.parse_draft(SAMPLE)[0])[1]


# ---------- check ----------

def test_check_records_a_sync_base_for_an_in_sync_story(world):
    reports = ds.check(world.draft)
    assert [r.state for r in reports] == ["in-sync", "not-created"]
    saved = json.loads((world.dir / ".sync" / "draft.md.json").read_text(encoding="utf-8"))
    assert saved["stories"]["TRSC-100"]["description"] == story1_description()


def test_check_reports_a_story_edited_in_the_file(world):
    ds.check(world.draft)
    edit_file(world, "Some text.", "Some changed text.")
    assert ds.check(world.draft)[0].state == "file-ahead"


def test_check_reports_a_story_edited_in_jira_with_the_author(world):
    ds.check(world.draft)
    world.jira.edit("TRSC-100", description=story1_description().replace("Some text.", "Edited in JIRA."))
    report = ds.check(world.draft)[0]
    assert report.state == "jira-ahead"
    assert [(h["author"], h["items"][0]["field"]) for h in report.new_history] == [("Colleague", "description")]
    assert "by Colleague: description edited" in ds.render([report])


def test_check_reports_a_conflict_when_both_sides_changed(world):
    ds.check(world.draft)
    world.jira.edit("TRSC-100", description=story1_description() + "\n\nAdded in JIRA.")
    edit_file(world, "Some text.", "Some text, edited in the file.")
    report = ds.check(world.draft)[0]
    assert report.state == "conflict"
    assert "changed in the file:" in ds.render([report]) and "changed in JIRA:" in ds.render([report])


def test_check_without_a_recorded_sync_reports_a_difference(world):
    world.jira.edit("TRSC-100", description="something else entirely")
    assert ds.check(world.draft)[0].state == "differs"


def test_check_treats_identical_edits_on_both_sides_as_in_sync_and_moves_the_base(world):
    ds.check(world.draft)
    new = story1_description().replace("Some text.", "Same edit.")
    world.jira.edit("TRSC-100", description=new)
    edit_file(world, "Some text.", "Same edit.")
    assert ds.check(world.draft)[0].state == "in-sync"
    saved = json.loads((world.dir / ".sync" / "draft.md.json").read_text(encoding="utf-8"))
    assert saved["stories"]["TRSC-100"]["description"] == new


def test_check_ignores_the_jira_editor_re_serialising_question_bullets(world):
    ds.check(world.draft)
    world.jira.issues["TRSC-100"]["description"] = story1_description().replace("\n* *Q:*", "\n * *Q:*")
    assert ds.check(world.draft)[0].state == "in-sync"


def test_pull_after_an_edit_in_the_jira_editor_ends_in_sync(world):
    ds.check(world.draft)
    edited = story1_description().replace("Some text.", "Edited in JIRA.").replace("\n* *Q:*", "\n * *Q:*")
    world.jira.edit("TRSC-100", description=edited)
    out = ds.pull(world.draft, apply=True)
    assert any("verified" in line for line in out)
    assert "- **Q:** Is it ready?" in world.draft.read_bytes().decode("utf-8")


def test_check_reports_a_story_that_cannot_be_read(world):
    edit_file(world, "TRSC-100", "TRSC-999")
    report = ds.check(world.draft)[0]
    assert report.state == "error" and "999" in report.error


def test_existing_comments_are_listed_on_the_first_check_only(world):
    world.jira.comment("TRSC-100", "1", "Colleague", "An old comment")
    assert [c["id"] for c in ds.check(world.draft)[0].new_comments] == ["1"]
    assert ds.check(world.draft)[0].new_comments == []


def test_new_comments_are_listed_until_acknowledged(world):
    ds.check(world.draft)
    world.jira.comment("TRSC-100", "7", "Colleague", "Looks good")
    assert [c["id"] for c in ds.check(world.draft)[0].new_comments] == ["7"]
    assert [c["id"] for c in ds.check(world.draft)[0].new_comments] == ["7"]
    assert "marked as seen" in ds.ack(world.draft)[0]
    assert ds.check(world.draft)[0].new_comments == []


# ---------- pull ----------

def test_pull_dry_run_leaves_the_file_alone(world):
    ds.check(world.draft)
    world.jira.edit("TRSC-100", description=story1_description().replace("Some text.", "Edited in JIRA."))
    out = ds.pull(world.draft)
    assert world.draft.read_bytes().decode("utf-8") == SAMPLE
    assert any("would pull" in line for line in out)


def test_pull_apply_brings_a_jira_edit_into_the_file(world):
    ds.check(world.draft)
    world.jira.edit("TRSC-100", description=story1_description().replace("Some text.", "Some text, edited in JIRA."))
    out = ds.pull(world.draft, apply=True)
    new = world.draft.read_bytes().decode("utf-8")
    assert new.replace("Some text, edited in JIRA.", "Some text.") == SAMPLE
    assert (world.dir / ".sync" / "draft.md.bak").read_bytes().decode("utf-8") == SAMPLE
    assert any("verified" in line for line in out)
    assert ds.check(world.draft)[0].new_history == []


def test_pull_writes_answers_typed_in_jira_in_the_file_format(world):
    ds.check(world.draft)
    answered = story1_description().replace("Is it ready?" + BR + "*A:*\n", "Is it ready?" + BR + "*A:* Yes, next sprint.\n")
    world.jira.edit("TRSC-100", description=answered)
    ds.pull(world.draft, apply=True)
    assert "- **Q:** Is it ready?\n  **A:** Yes, next sprint.\n- **Q:** Who owns it?" in world.draft.read_bytes().decode("utf-8")


def test_pull_refuses_when_both_sides_changed_unless_forced(world):
    ds.check(world.draft)
    world.jira.edit("TRSC-100", description=story1_description() + "\n\nAdded in JIRA.")
    edit_file(world, "Some text.", "Some text, edited in the file.")
    before = world.draft.read_bytes()
    out = ds.pull(world.draft, apply=True)
    assert world.draft.read_bytes() == before and "nothing to pull" in out[0]
    ds.pull(world.draft, apply=True, force=True)
    assert "Added in JIRA." in world.draft.read_bytes().decode("utf-8")
    assert (world.dir / ".sync" / "draft.md.bak").read_bytes() == before


# ---------- push ----------

def test_push_dry_run_writes_nothing(world):
    ds.check(world.draft)
    edit_file(world, "Some text.", "Some new text.")
    out = ds.push(world.draft)
    assert world.jira.writes == [] and any("would push description" in line for line in out)


def test_push_apply_sends_only_the_changed_field_and_verifies(world):
    ds.check(world.draft)
    edit_file(world, "Some text.", "Some new text.")
    out = ds.push(world.draft, apply=True)
    (key, fields), = world.jira.writes
    assert key == "TRSC-100" and list(fields) == ["description"] and "Some new text." in fields["description"]
    assert any("verified" in line for line in out)
    assert ds.check(world.draft)[0].state == "in-sync"


def test_push_sends_a_changed_summary(world):
    ds.check(world.draft)
    edit_file(world, "First story", "Renamed story")
    ds.push(world.draft, apply=True)
    assert world.jira.writes == [("TRSC-100", {"summary": "Renamed story"})]


def test_push_refuses_when_jira_changed_since_the_last_sync(world):
    ds.check(world.draft)
    world.jira.edit("TRSC-100", description="edited by someone else")
    out = ds.push(world.draft, apply=True)
    assert world.jira.writes == [] and "nothing to push" in out[0]


def test_push_force_overwrites_after_a_conflict(world):
    ds.check(world.draft)
    world.jira.edit("TRSC-100", description="edited by someone else")
    edit_file(world, "Some text.", "Some new text.")
    assert ds.push(world.draft, apply=True)[0].startswith("Story 1 TRSC-100: nothing to push")
    ds.push(world.draft, apply=True, force=True)
    assert len(world.jira.writes) == 1 and "Some new text." in world.jira.issues["TRSC-100"]["description"]


def test_only_limits_the_stories_that_are_pushed(world):
    text = SAMPLE.replace("## Story 2 — New thing", "## Story 2 — TRSC-101")
    world.draft.write_bytes(text.encode("utf-8"))
    summary, description = ds.story_content(ds.parse_draft(text)[1])
    world.jira.add("TRSC-101", summary, description)
    ds.check(world.draft)
    edit_file(world, "Some text.", "One")
    edit_file(world, "Text two.", "Two")
    ds.push(world.draft, apply=True, only=["TRSC-101"])
    assert [key for key, _ in world.jira.writes] == ["TRSC-101"]


# ---------- create ----------

def test_create_dry_run_shows_what_would_be_created(world):
    out = ds.create(world.draft)
    assert world.jira.created == []
    assert "would create Bug 'Second story'" in out[0] and "component Comp B" in out[0] and "3 points" in out[0]


def test_create_needs_an_epic_and_a_component(world):
    edit_file(world, "component: Comp B\n", "")
    edit_file(world, "epic: bug fixing", "epic: no such alias")
    out = ds.create(world.draft, apply=True)
    assert world.jira.created == []
    assert "needs an epic: line" in out[0] and "needs a component: line" in out[0]


def test_create_resolves_an_epic_alias_and_passes_every_field_explicitly(world):
    ds.create(world.draft, apply=True)
    (fields,) = world.jira.created
    assert fields["epic_link"].startswith("LPDA-") and fields["epic_link"] != "bug fixing"
    assert (fields["summary"], fields["issue_type"], fields["component"], fields["story_points"]) == ("Second story", "Bug", "Comp B", 3)
    assert fields["description"] == "*Background*\n\nText two."


def test_create_writes_the_key_into_the_heading_and_syncs(world):
    out = ds.create(world.draft, apply=True)
    assert "## Story 2 — New thing — TRSC-200" in world.draft.read_bytes().decode("utf-8")
    assert any("created TRSC-200" in line for line in out) and any("verified" in line for line in out)
    assert [r.state for r in ds.check(world.draft)] == ["in-sync", "in-sync"]


def test_create_is_all_or_nothing(world):
    text = SAMPLE.replace("component: Comp B\n", "").replace(
        "## Resolved", "## Story 3 — Third\n\nThird story\nepic: LPDA-5\ncomponent: C\n\n*Background*\n\nText three.\n\n---\n\n## Resolved")
    world.draft.write_bytes(text.encode("utf-8"))
    out = ds.create(world.draft, apply=True)
    assert world.jira.created == [] and out[-1].startswith("Nothing was created")


def test_create_only_takes_the_chosen_story_number(world):
    text = SAMPLE.replace(
        "## Resolved", "## Story 3 — Third\n\nThird story\nepic: LPDA-5\ncomponent: C\n\n*Background*\n\nText three.\n\n---\n\n## Resolved")
    world.draft.write_bytes(text.encode("utf-8"))
    ds.create(world.draft, apply=True, only=["3"])
    assert [f["summary"] for f in world.jira.created] == ["Third story"]


# ---------- the real JIRA wrappers and the command line ----------

def test_fetch_issue_reads_text_comments_and_history_from_jira_client():
    issue = SimpleNamespace(
        fields=SimpleNamespace(
            summary=" Title ", description="a\r\nb\r\n",
            comment=SimpleNamespace(comments=[SimpleNamespace(id=5, author=SimpleNamespace(displayName="Ann"), created="t1", body="hi\r\n")])),
        changelog=SimpleNamespace(histories=[
            SimpleNamespace(id="12", author=SimpleNamespace(displayName="Bob"), created="t3",
                            items=[SimpleNamespace(field="description", fromString="x", toString="y")]),
            SimpleNamespace(id="3", created="t2", items=[SimpleNamespace(field="status", fromString="To Do", toString="Done")]),
        ]))
    with patch("jira_client.jira") as jira:
        jira.issue.return_value = issue
        result = ds.fetch_issue("TRSC-1")
    jira.issue.assert_called_once_with("TRSC-1", expand="changelog")
    assert (result["summary"], result["description"]) == ("Title", "a\nb")
    assert result["comments"] == [{"id": "5", "author": "Ann", "created": "t1", "body": "hi"}]
    assert [(h["id"], h["author"]) for h in result["history"]] == [(3, "?"), (12, "Bob")]


def test_write_and_make_issue_go_through_jira_client():
    with patch("jira_client.update_issue") as update, patch("jira_client.create_issue") as create:
        create.return_value = SimpleNamespace(key="TRSC-9")
        ds.write_issue("TRSC-1", description="d")
        assert ds.make_issue(summary="s", epic_link="LPDA-1") == "TRSC-9"
    update.assert_called_once_with("TRSC-1", description="d")
    create.assert_called_once_with(summary="s", epic_link="LPDA-1")


def test_main_check_prints_the_report(world, capsys):
    assert ds.main(["check", str(world.draft)]) == 0
    out = capsys.readouterr().out
    assert "Story 1 TRSC-100: in sync" in out and "Story 2: not in JIRA yet" in out


def test_main_push_is_a_dry_run_without_apply(world, capsys):
    ds.check(world.draft)
    edit_file(world, "Some text.", "Some new text.")
    ds.main(["push", str(world.draft)])
    assert "Dry run only" in capsys.readouterr().out and world.jira.writes == []


# ---------- single-story files ----------

SINGLE = """Show the template to chain agencies

*Background*

The template replaces the regular one.

```
code block
```

*Open Questions*

* *1. Claim:* Which value does the claim have?
"""

SINGLE_WITH_FIELDS = """Brand new story
epic: bug fixing
component: Service center, Mail Service
points: 2

*Background*

Text.
"""


def make_single(world, name, text=SINGLE, key="TRSC-300", in_jira=True):
    path = world.dir / name
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    if in_jira:
        summary, description = ds.story_content(ds.parse_draft(text, key)[0])
        world.jira.add(key, summary, description)
    return path


def test_single_story_is_read_without_a_heading():
    (story,) = ds.parse_draft(SINGLE_WITH_FIELDS, "TRSC-300")
    assert (story.single, story.number, story.key, story.heading_line) == (True, 1, "TRSC-300", None)
    assert story.summary == "Brand new story"
    assert story.fields == {"epic": "bug fixing", "component": "Service center, Mail Service", "points": "2"}
    assert story.description_md == "*Background*\n\nText."


def test_single_story_without_field_lines():
    (story,) = ds.parse_draft(SINGLE)
    assert (story.key, story.fields, story.summary) == (None, {}, "Show the template to chain agencies")
    assert story.description_md.startswith("*Background*") and story.description_md.endswith("the claim have?")


def test_a_file_starting_with_a_markdown_heading_is_not_a_story_file():
    with pytest.raises(ds.DraftError, match="starts with a markdown heading"):
        ds.parse_draft("# Some notes\n\nNot a story.\n")


def test_an_empty_file_is_rejected():
    with pytest.raises(ds.DraftError, match="empty"):
        ds.parse_draft("\n  \n")


def test_a_story_heading_that_cannot_be_read_is_an_error_instead_of_being_skipped():
    with pytest.raises(ds.DraftError, match="Line 3.*cannot read the story heading"):
        ds.parse_draft("# Title\n\n## Story one — x\n\nSummary\n")


def test_a_story_without_a_summary_is_an_error():
    with pytest.raises(ds.DraftError, match="Story 1 has no summary"):
        ds.parse_draft("## Story 1 — TRSC-1\n\n---\n\n## Story 2 — TRSC-2\n\nSummary\n")


@pytest.mark.parametrize("heading", ["## Story 1 - TRSC-7", "## Story 1 – TRSC-7", "## Story 1 — TRSC-7", "## Story 1 —  TRSC-7  "])
def test_story_heading_separators(heading):
    (story,) = ds.parse_draft(f"{heading}\n\nSummary\n")
    assert (story.number, story.key) == (1, "TRSC-7")


def test_key_comes_from_the_file_name(world):
    path = make_single(world, "TRSC-300-template-trigger.md")
    (report,) = ds.check(path)
    assert (report.state, report.story.key, report.story.single) == ("in-sync", "TRSC-300", True)


def test_key_option_names_the_story_of_a_file_without_a_key_in_its_name(world):
    path = make_single(world, "item.md")
    assert ds.check(path)[0].state == "not-created"
    (report,) = ds.check(path, key="trsc-300")
    assert (report.state, report.story.key) == ("in-sync", "TRSC-300")


def test_file_name_and_key_option_must_agree(world):
    path = make_single(world, "TRSC-300-x.md")
    with pytest.raises(ds.DraftError, match="TRSC-300.*TRSC-301"):
        ds.check(path, key="TRSC-301")


def test_key_option_is_for_single_story_files_only(world):
    with pytest.raises(ds.DraftError, match="single-story"):
        ds.check(world.draft, key="TRSC-100")


def test_a_malformed_key_option_is_rejected(world):
    path = make_single(world, "item.md")
    with pytest.raises(ds.DraftError, match="not a JIRA key"):
        ds.check(path, key="3118")


def test_single_story_pull_and_push_keep_the_line_endings(world):
    path = make_single(world, "TRSC-300-x.md")
    assert ds.check(path)[0].state == "in-sync"
    description = ds.story_content(ds.parse_draft(SINGLE)[0])[1]
    world.jira.edit("TRSC-300", description=description.replace("regular one.", "regular one, says JIRA."))
    ds.pull(path, apply=True)
    raw = path.read_bytes().decode("utf-8")
    assert "regular one, says JIRA." in raw and "\r\n" in raw and "\n" not in raw.replace("\r\n", "")
    path.write_bytes(raw.replace("Which value", "Which exact value").encode("utf-8"))
    ds.push(path, apply=True)
    assert "Which exact value" in world.jira.issues["TRSC-300"]["description"]
    assert ds.check(path)[0].state == "in-sync"


def test_first_push_to_a_story_the_file_was_never_synced_with_needs_force(world):
    path = make_single(world, "item.md", in_jira=False)
    world.jira.add("TRSC-300", "Another story entirely", "*Background*\n\nSomething else.")
    out = ds.push(path, apply=True, key="TRSC-300")
    assert world.jira.writes == []
    assert "nothing to push" in out[0] and "never been synced" in out[0]
    out = ds.push(path, apply=True, force=True, key="TRSC-300")
    assert len(world.jira.writes) == 1 and "('Another story entirely')" in out[0]
    assert ds.check(path, key="TRSC-300")[0].state == "in-sync"


def test_writes_show_the_title_of_the_story_in_jira(world):
    ds.check(world.draft)
    edit_file(world, "Some text.", "Some new text.")
    out = ds.push(world.draft)
    assert any("('First story'): would push description" in line for line in out)


def test_first_check_lists_comments_but_not_the_whole_history(world):
    world.jira.edit("TRSC-100", description=story1_description())
    world.jira.comment("TRSC-100", "1", "Colleague", "A comment")
    report = ds.check(world.draft)[0]
    assert report.new_history == [] and [c["id"] for c in report.new_comments] == ["1"]


def test_only_that_matches_no_story_is_an_error(world):
    with pytest.raises(ds.DraftError, match="No story matches --only TRSC-999"):
        ds.push(world.draft, only=["TRSC-999"])
    with pytest.raises(ds.DraftError, match="No story matches"):
        ds.pull(world.draft, only=["9"])


def test_create_with_nothing_left_to_create_says_so(world):
    ds.create(world.draft, apply=True)
    assert ds.create(world.draft, apply=True) == ["Nothing to create: every story already has a JIRA key."]


def test_create_single_story_dry_run_names_the_copy(world):
    path = make_single(world, "item.md", SINGLE_WITH_FIELDS, in_jira=False)
    out = ds.create(path)
    assert world.jira.created == []
    assert "would create Story 'Brand new story'" in out[0] and "components Service center, Mail Service" in out[0]
    assert "2 points" in out[0] and "<KEY>-brand-new-story.md" in out[0]


def test_create_single_story_saves_a_named_copy_and_leaves_the_original(world):
    path = make_single(world, "item.md", SINGLE_WITH_FIELDS, in_jira=False)
    original = path.read_bytes()
    out = ds.create(path, apply=True)
    (fields,) = world.jira.created
    assert (fields["summary"], fields["issue_type"], fields["component"], fields["story_points"]) == ("Brand new story", "Story", "Service center", 2)
    assert fields["epic_link"].startswith("LPDA-") and fields["description"] == "*Background*\n\nText."
    copy = world.dir / "TRSC-200-brand-new-story.md"
    assert copy.read_bytes() == original and path.read_bytes() == original
    assert any("created TRSC-200" in line for line in out) and any("verified" in line for line in out)
    assert ds.check(copy)[0].state == "in-sync"


def test_create_adds_the_other_components_with_a_follow_up_update(world):
    path = make_single(world, "item.md", SINGLE_WITH_FIELDS, in_jira=False)
    ds.create(path, apply=True)
    ((key, fields),) = world.jira.writes
    assert key == "TRSC-200"
    assert fields == {"fields": {"components": [{"name": "Service center"}, {"name": "Mail Service"}]}}


def test_create_refuses_a_file_that_is_already_linked_to_a_story_by_its_name(world):
    path = make_single(world, "TRSC-300-x.md", SINGLE_WITH_FIELDS, in_jira=False)
    with pytest.raises(ds.DraftError, match="linked to TRSC-300"):
        ds.create(path, apply=True)
    assert world.jira.created == []


def test_create_does_not_take_a_key_option(world):
    path = make_single(world, "item.md", SINGLE_WITH_FIELDS, in_jira=False)
    with pytest.raises(ds.DraftError, match="--key names an existing story"):
        ds.create(path, key="TRSC-1")


def test_create_does_not_overwrite_an_existing_named_copy(world):
    path = make_single(world, "item.md", SINGLE_WITH_FIELDS, in_jira=False)
    existing = world.dir / "TRSC-200-brand-new-story.md"
    existing.write_bytes(b"keep me")
    out = ds.create(path, apply=True)
    assert existing.read_bytes() == b"keep me"
    assert any("not saved as a named copy" in line for line in out)


def test_a_refusal_midway_keeps_the_keys_of_the_stories_already_created(world):
    text = SAMPLE.replace(
        "## Resolved", "## Story 3 — Third\n\nThird story\nepic: LPDA-5\ncomponent: C\n\n*Background*\n\nText three.\n\n---\n\n## Resolved")
    world.draft.write_bytes(text.encode("utf-8"))
    world.jira.create_budget = 1
    with pytest.raises(ds.DraftError) as excinfo:
        ds.create(world.draft, apply=True)
    assert "NOT created" in str(excinfo.value) and "created TRSC-200" in str(excinfo.value)
    saved = world.draft.read_bytes().decode("utf-8")
    assert "## Story 2 — New thing — TRSC-200" in saved and "## Story 3 — Third\n" in saved
    world.jira.create_budget = None
    ds.create(world.draft, apply=True)
    assert [f["summary"] for f in world.jira.created] == ["Second story", "Third story"]


def test_a_byte_order_mark_is_ignored(tmp_path):
    p = tmp_path / "bom.md"
    p.write_bytes(b"\xef\xbb\xbfSummary line\n\nBody\n")
    _, _, (story,) = ds.load(p)
    assert story.summary == "Summary line"


@pytest.mark.parametrize("text,slug", [
    ("Show the shop window template", "show-the-shop-window-template"),
    ("Äpfel & Birnen: 100 % Spaß!", "pfel-birnen-100-spa"),
    ("A very long summary that keeps on going and going and going", "a-very-long-summary-that-keeps-on-going"),
    ("!!!", "story"),
])
def test_slugify(text, slug):
    assert ds.slugify(text) == slug


def test_main_reports_a_problem_with_the_file_without_a_traceback(tmp_path, capsys):
    p = tmp_path / "notes.md"
    p.write_text("# Just notes\n\nNothing here.\n", encoding="utf-8")
    assert ds.main(["check", str(p)]) == 2
    assert "Error: No stories found" in capsys.readouterr().err


def test_main_key_option_checks_a_story_against_a_file_without_a_key_in_its_name(world, capsys):
    path = make_single(world, "item.md")
    assert ds.main(["check", str(path), "--key", "TRSC-300"]) == 0
    assert "TRSC-300: in sync" in capsys.readouterr().out


# ---------- the JIRA editor's formatting is not a change ----------

FILE_MD = """*Design*

* first
* second

*Technical Details*

Some text.

```
if x:
    y = 1
```

*Open questions*

- **Q:** Ready?
  **A:**
- **Q:** Owner?
  **A:** The platform team."""

EDITOR = (
    "*Design*\n * first\n * second\n*Technical Details*\nSome text.\n{code:java}\nif x:\n    y = 1\n{code}\n"
    "*Open questions*\n * *Q:* Ready?" + BR + "*A:*\n * *Q:* Owner?" + BR + "*A:* The platform team."
)


def editor_style(text):
    """What the JIRA editor makes of a description when someone saves it: no blank lines, a space before bullets, java code blocks."""
    out, inside = [], False
    for line in text.split("\n"):
        if not line.strip() and not inside:
            continue
        if not inside and line == "{code}":
            line, inside = "{code:java}", True
        elif not inside and line.startswith("{code:"):
            inside = True
        elif inside and line == "{code}":
            inside = False
        elif not inside and line.startswith(("* ", "** ", "# ", "## ")):
            line = " " + line
        out.append(line)
    return "\n".join(out)


def same_as_jira(merged, live):
    return ds.loose(ds.md_to_jira(merged)) == ds.loose(live)


def test_loose_ignores_blank_lines_spacing_and_the_language_of_a_code_block():
    assert ds.loose("a\n\n * b \n{code:java}\nx\n{code}") == ds.loose("a\n* b\n{code}\nx\n{code}")
    assert ds.loose("```java\nx\n```") == ds.loose("```\nx\n```")
    assert ds.loose("a\nb") != ds.loose("a\nc")


@pytest.mark.parametrize("file,live,base,expected", [
    (("s", "a\n\nb"), ("s", " a\nb"), None, "in-sync"),
    (("s", "{code}\nx\n{code}"), ("s", "{code:java}\nx\n{code}"), None, "in-sync"),
    (("s", "a\n\nb"), ("s", "a\nc"), None, "differs"),
    (("s", "a\nb"), ("s", " a\n\nb"), ("s", "a\nb"), "in-sync"),
    (("s", "a\nb2"), ("s", " a\n\nb"), ("s", "a\nb"), "file-ahead"),
    (("s", "a\nb"), ("s", " a\n\nb2"), ("s", "a\nb"), "jira-ahead"),
])
def test_classify_ignores_formatting_only_differences(file, live, base, expected):
    assert ds.classify(file, live, base) == expected


def test_check_ignores_everything_the_jira_editor_re_serialises(world):
    world.jira.issues["TRSC-100"]["description"] = editor_style(story1_description())
    assert ds.check(world.draft)[0].state == "in-sync"


def test_push_of_a_rename_does_not_resend_a_description_that_only_differs_in_formatting(world):
    ds.check(world.draft)
    world.jira.issues["TRSC-100"]["description"] = editor_style(story1_description())
    edit_file(world, "First story", "Renamed story")
    ds.push(world.draft, apply=True)
    assert world.jira.writes == [("TRSC-100", {"summary": "Renamed story"})]


def test_merge_leaves_the_file_alone_when_jira_only_re_formatted_it():
    assert ds.merge_description(FILE_MD, EDITOR) == FILE_MD


def test_merge_puts_an_answer_typed_in_jira_where_it_belongs():
    live = EDITOR.replace("Ready?" + BR + "*A:*", "Ready?" + BR + "*A:* Yes, next sprint.")
    merged = ds.merge_description(FILE_MD, live)
    assert merged == FILE_MD.replace("  **A:**\n- **Q:** Owner?", "  **A:** Yes, next sprint.\n- **Q:** Owner?")
    assert same_as_jira(merged, live)


def test_merge_adds_a_bullet_to_the_end_of_a_list_without_splitting_the_list():
    live = EDITOR.replace(" * second\n", " * second\n * third\n")
    merged = ds.merge_description(FILE_MD, live)
    assert merged == FILE_MD.replace("* second\n\n*Technical", "* second\n* third\n\n*Technical")
    assert same_as_jira(merged, live)


def test_merge_keeps_the_blank_line_after_a_list_when_its_last_bullet_is_removed():
    live = EDITOR.replace(" * second\n", "")
    merged = ds.merge_description(FILE_MD, live)
    assert merged == FILE_MD.replace("* first\n* second\n\n", "* first\n\n")
    assert same_as_jira(merged, live)


def test_merge_separates_a_new_paragraph_from_its_neighbours():
    merged = ds.merge_description("First paragraph.\n\nThird paragraph.", "First paragraph.\nSecond paragraph.\nThird paragraph.")
    assert merged == "First paragraph.\n\nSecond paragraph.\n\nThird paragraph."


def test_merge_appends_a_new_question_right_after_the_last_one():
    live = EDITOR + "\n * *Q:* New?" + BR + "*A:*"
    merged = ds.merge_description(FILE_MD, live)
    assert merged == FILE_MD + "\n- **Q:** New?\n  **A:**"
    assert same_as_jira(merged, live)


def test_merge_keeps_the_indentation_of_a_line_added_inside_a_code_block():
    live = EDITOR.replace("    y = 1\n", "    y = 1\n    z = 2\n")
    merged = ds.merge_description(FILE_MD, live)
    assert merged == FILE_MD.replace("    y = 1\n```", "    y = 1\n    z = 2\n```")


def test_merge_replaces_a_changed_line_and_keeps_the_blank_lines_around_it():
    live = EDITOR.replace("Some text.", "Some other text.")
    merged = ds.merge_description(FILE_MD, live)
    assert merged == FILE_MD.replace("Some text.", "Some other text.")


def test_merge_keeps_the_blank_line_in_front_of_a_replaced_bullet_that_starts_a_second_list():
    assert ds.merge_description("* a\n\n* b\n* c", " * a\n * x\n * c") == "* a\n\n* x\n* c"


def test_merge_into_an_empty_description_takes_jira_s_text():
    assert ds.merge_description("", "Only line.") == "Only line."
    assert ds.merge_description("Old.", "") == ""


def test_pull_after_an_edit_in_the_jira_editor_keeps_the_files_formatting(world):
    ds.check(world.draft)
    edited = editor_style(story1_description().replace("Some text.", "Edited in JIRA."))
    world.jira.edit("TRSC-100", description=edited)
    out = ds.pull(world.draft, apply=True)
    assert any("verified" in line for line in out)
    assert world.draft.read_bytes().decode("utf-8") == SAMPLE.replace("Some text.", "Edited in JIRA.")


# ---------- what counts as a change, and what a review shows ----------

CODE = '{code}\n{\n  "a": 1\n}\n{code}'


def test_indentation_inside_a_code_block_is_a_change_but_the_editor_s_formatting_is_not():
    assert ds.loose("Text.\n" + CODE) != ds.loose("Text.\n" + CODE.replace('  "a"', '    "a"'))
    editor = "Text.\n\n" + CODE.replace("{code}\n{", "{code:json}\n{") + "\n"
    assert ds.loose("Text.\n" + CODE) == ds.loose(editor)


def test_a_re_indented_code_block_in_the_file_is_pushed(world):
    ds.check(world.draft)
    edit_file(world, '{"a": 1}', '  {"a": 1}')
    out = ds.push(world.draft, apply=True)
    assert any("verified" in line for line in out)
    assert '\n  {"a": 1}\n' in world.jira.issues["TRSC-100"]["description"]


def test_a_re_indented_code_block_in_jira_is_pulled(world):
    ds.check(world.draft)
    world.jira.edit("TRSC-100", description=story1_description().replace('{"a": 1}', '  {"a": 1}'))
    out = ds.pull(world.draft, apply=True)
    assert any("verified" in line for line in out)
    assert world.draft.read_bytes().decode("utf-8") == SAMPLE.replace('{"a": 1}', '  {"a": 1}')


def test_merge_adds_no_blank_lines_inside_a_code_block():
    file_md = "```\nfirst\nsecond\n```"
    assert ds.merge_description(file_md, "{code}\nfirst\nnew\nsecond\n{code}") == "```\nfirst\nnew\nsecond\n```"
    assert ds.merge_description(file_md, "{code}\nfirst\nchanged\n{code}") == "```\nfirst\nchanged\n```"


def test_merge_separates_a_new_code_block_from_the_text_around_it():
    merged = ds.merge_description("Text.\n\nMore text.", "Text.\n{code}\nx\n{code}\nMore text.")
    assert merged == "Text.\n\n```\nx\n```\n\nMore text."


def test_a_long_line_that_changed_is_shown_as_the_changed_words():
    question = "Which environment is used for the validation and who provides the test users for it? " * 4
    old = "intro\n* *Q:* " + question + "*A:* Partly answered, details follow in the next sprint.\noutro"
    new = old.replace("in the next sprint.", "in the sprint after next.")
    out = ds._diff(old, new, "JIRA", "file")
    assert len(out) == 2 and out[0].startswith("   ~")
    assert "[-next sprint.-]" in out[0] and "{+sprint after next.+}" in out[0]
    assert len(out[0]) < 200 < len(old.splitlines()[1])
    assert "only in JIRA" in out[1] and "only in file" in out[1]


def test_a_long_line_that_was_rewritten_is_shown_as_two_plain_lines():
    old, new = "a" * 300, "b" * 300
    assert ds._diff(old, new, "JIRA", "file") == ["   -" + old, "   +" + new]


def test_short_changed_lines_are_shown_as_minus_and_plus_lines():
    assert ds._diff("a\nb", "a\nc", "JIRA", "file") == ["   -b", "   +c"]


def test_a_line_that_starts_with_dashes_is_shown_in_a_diff():
    assert ds._diff("a\n-- note\nb", "a\nb", "file", "JIRA") == ["   --- note"]


def test_a_very_long_line_says_how_much_was_cut():
    assert ds._diff("a", "a\n" + "x" * 1500, "file", "JIRA") == ["   +" + "x" * 1000 + " ... [+500 more characters]"]


def test_comments_are_shown_in_full_and_a_cut_is_marked(world):
    world.jira.comment("TRSC-100", "7", "Colleague", "Start. " + "word " * 300 + "THE END")
    world.jira.comment("TRSC-100", "8", "Colleague", "y" * 3500)
    out = ds.render(ds.check(world.draft))
    assert "THE END" in out
    assert "y" * 3000 + " ... [+500 more characters]" in out
