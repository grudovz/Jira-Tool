"""Keeps a draft file (test 1/drafts/stories/*.md) and its JIRA stories in sync, for /syncdraft.

A draft file holds either several stories, one block each,
    ## Story 1 — TRSC-3094     (create adds the key; a title or "(REVISED)" may stand next to it)
    <summary: first non-blank line>
    issue: / epic: (or feature:) / component: / points:     (optional field lines)
    <description in JIRA wiki markup, code blocks as ``` fences>
    *Open questions*          (optional: "- **Q:** text" followed by "  **A:** answer")
    ---
or ONE story: the same block without the "## Story" heading. The key of a single story comes from the file
name (TRSC-1234-short-title.md) or from --key. A file with neither, such as item.md (which is
reused for whichever story is current), is a story that is not in JIRA yet.
File and JIRA hold the same text except ``` fences <-> {code}/{code:lang} and Q/A bullets <-> "* *Q:* text \\\\ *A:* answer".

Run from "test 1". pull, push and create only show what they would do until --apply is given;
check and ack never write to JIRA or the draft (they only update the sync record):
    python draft_sync.py check|pull|push|create|ack <draft.md> [--apply] [--force] [--only KEY_OR_NUMBER ...] [--key KEY]
The last known JIRA text of each story is kept in .sync/<draft>.json next to the draft, so a change can be told apart as
made in the file, made in JIRA, or in both (a conflict, which is never merged automatically). A file is only
written to a story it has been synced with before; the first time needs --force, after reading the diff.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import sys
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from epic_aliases import resolve_epic_alias

KEY_RE = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
FILE_KEY_RE = re.compile(r"^([A-Z][A-Z0-9]+-\d+)(?=[-_. ]|$)")
STORY_HEAD_RE = re.compile(r"^## Story\b")
HEADING_RE = re.compile(r"^## Story (\d+)\b[ \t]*(?:[—–-][ \t]*(.*?))?[ \t]*$")
FIELD_RE = re.compile(r"^(issue|epic|feature|component|points?)\s*:\s*(.*?)\s*$", re.IGNORECASE)
FIELD_NAMES = {"issue": "issue_type", "epic": "epic", "feature": "epic", "component": "component", "point": "points", "points": "points"}
FENCE_MD = re.compile(r"^```([\w+-]*)\n(.*?)\n```[ \t]*$", re.MULTILINE | re.DOTALL)
FENCE_JIRA = re.compile(r"^\{code(?::([\w+-]+))?\}\n(.*?)\n\{code\}[ \t]*$", re.MULTILINE | re.DOTALL)
QA_MD = re.compile(r"^- \*\*Q:\*\* (.*)\n  \*\*A:\*\*(.*)((?:\n  \S.*)*)$", re.MULTILINE)
QA_JIRA = re.compile(r"^[ \t]*\* \*Q:\* (.*?)\s*\\\\\s*\*A:\*(.*)$", re.MULTILINE)
BREAK = " \\\\ "  # JIRA's forced line break, between the question and the answer and between answer lines
SPLIT_BREAK = re.compile(r"\s*\\\\\s*")

STATE_TEXT = {
    "in-sync": "in sync",
    "file-ahead": "edited in the file since the last sync (push sends it to JIRA)",
    "jira-ahead": "edited in JIRA since the last sync (pull brings it into the file)",
    "conflict": "edited in both the file and JIRA since the last sync",
    "differs": "file and JIRA differ and this file has never been synced with this story: check it is the right story and key, read the diff, then use --force",
    "not-created": "not in JIRA yet (create makes it; for an existing story put its key in the heading, the file name or --key)",
    "error": "could not be read from JIRA",
}


class DraftError(Exception):
    """A problem with the draft file or the command, shown to the user instead of a traceback."""


def norm(text: Optional[str]) -> str:
    return (text or "").replace("\r\n", "\n").strip()


def _fence_to_jira(m: "re.Match[str]") -> str:
    opener = "{code:%s}" % m.group(1) if m.group(1) else "{code}"
    return opener + "\n" + m.group(2) + "\n{code}"


def _fence_to_md(m: "re.Match[str]") -> str:
    return "```" + (m.group(1) or "") + "\n" + m.group(2) + "\n```"


def _qa_to_jira(m: "re.Match[str]") -> str:
    parts = [m.group(2).rstrip()] + [line.strip() for line in m.group(3).split("\n")[1:]]
    return "* *Q:* " + m.group(1) + BREAK + "*A:*" + BREAK.join(parts)


def _qa_to_md(m: "re.Match[str]") -> str:
    parts = SPLIT_BREAK.split(m.group(2))
    answer = "  **A:**" + parts[0].rstrip()
    return "- **Q:** " + m.group(1) + "\n" + answer + "".join("\n  " + p for p in parts[1:] if p)


def md_to_jira(text: str) -> str:
    return QA_MD.sub(_qa_to_jira, FENCE_MD.sub(_fence_to_jira, text))


def jira_to_md(text: str) -> str:
    return QA_JIRA.sub(_qa_to_md, FENCE_JIRA.sub(_fence_to_md, text))


def canon(text: str) -> str:
    """JIRA's text in the form this tool writes, so the editor re-serialising a Q/A bullet is not a change."""
    return norm(md_to_jira(jira_to_md(text)))


def slugify(text: str, limit: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if len(slug) > limit:
        if slug[limit] == "-":
            slug = slug[:limit]
        else:
            cut = slug[:limit]
            slug = cut[:cut.rfind("-")] if "-" in cut else cut
    return slug or "story"


@dataclass
class Story:
    number: int
    key: Optional[str]
    heading_rest: str
    heading_line: Optional[int]
    summary: str
    summary_line: int
    fields: Dict[str, str]
    desc_start: int
    desc_end: int
    description_md: str
    single: bool = False


def _read_block(lines: List[str], number: int, key: Optional[str], rest: str, heading_line: Optional[int],
                start: int, end: int, single: bool, label: str) -> Story:
    j = start
    while j < end and (not lines[j].strip() or lines[j].strip() == "---"):
        j += 1
    if j >= end:
        raise DraftError(f"{label} has no summary line.")
    fields: Dict[str, str] = {}
    k = j + 1
    while k < end:
        if not lines[k].strip():
            k += 1
            continue
        fm = FIELD_RE.match(lines[k])
        if not fm:
            break
        fields[FIELD_NAMES[fm.group(1).lower()]] = fm.group(2)
        k += 1
    desc_end = end
    while desc_end > k and (not lines[desc_end - 1].strip() or lines[desc_end - 1].strip() == "---"):
        desc_end -= 1
    desc_end = max(desc_end, k)
    return Story(number=number, key=key, heading_rest=rest, heading_line=heading_line, summary=lines[j].strip(),
                 summary_line=j, fields=fields, desc_start=k, desc_end=desc_end,
                 description_md="\n".join(lines[k:desc_end]), single=single)


def parse_draft(text: str, key: Optional[str] = None) -> List[Story]:
    """Several '## Story N' blocks, or one story without a heading (its key is the argument)."""
    lines = text.split("\n")
    heads = [i for i, line in enumerate(lines) if line.startswith("## ")]
    story_heads = [i for i in heads if STORY_HEAD_RE.match(lines[i])]
    if story_heads:
        stories: List[Story] = []
        for i in story_heads:
            m = HEADING_RE.match(lines[i])
            if not m:
                raise DraftError(f"Line {i + 1}: cannot read the story heading {lines[i]!r}; expected '## Story N — KEY'.")
            following = [h for h in heads if h > i]
            rest = m.group(2) or ""
            key_match = KEY_RE.search(rest)
            stories.append(_read_block(lines, int(m.group(1)), key_match.group(0) if key_match else None, rest, i,
                                       i + 1, following[0] if following else len(lines), False, f"Story {m.group(1)}"))
        return stories
    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    if first is None:
        raise DraftError("The file is empty.")
    if lines[first].lstrip().startswith("#"):
        raise DraftError(
            "No stories found: the file starts with a markdown heading and has no '## Story N — KEY' blocks. "
            "A draft file is either several '## Story N — KEY' blocks or one story that starts with its summary line.")
    return [_read_block(lines, 1, key, "", None, first, len(lines), True, "The story")]


def story_content(story: Story) -> Tuple[str, str]:
    return story.summary, norm(md_to_jira(story.description_md))


_FENCE = re.compile(r"^(?:```[\w+-]*|\{code(?::[\w+-]+)?\})$")


def _keys(lines: List[str]) -> List[Optional[str]]:
    """What each line counts as when two texts are compared, None for a blank line.

    The JIRA editor changes surrounding spaces and the language of a code block when it saves a description, so those
    do not count. Inside a code block the indentation does.
    """
    keys: List[Optional[str]] = []
    inside = False
    for raw in lines:
        line = raw.strip()
        if not line:
            keys.append(None)
        elif _FENCE.match(line):
            inside = not inside
            keys.append("```" if line.startswith("```") else "{code}")
        else:
            keys.append(raw.rstrip() if inside else line)
    return keys


def loose(text: str) -> str:
    """The text modulo that formatting: blank lines are ignored too."""
    return "\n".join(k for k in _keys(text.split("\n")) if k is not None)


def _same(a: Tuple[str, str], b: Tuple[str, str]) -> bool:
    return a[0] == b[0] and loose(a[1]) == loose(b[1])


def classify(file: Tuple[str, str], live: Tuple[str, str], base: Optional[Tuple[str, str]]) -> str:
    if _same(file, live):
        return "in-sync"
    if base is None:
        return "differs"
    file_changed, live_changed = not _same(file, base), not _same(live, base)
    if file_changed and live_changed:
        return "conflict"
    return "file-ahead" if file_changed else "jira-ahead"


_LISTY = re.compile(r"^(?:[ \t]+\S|[*#-]+[ \t])")  # a list item, or a line indented under one (the answer of a Q/A pair)
_EDITOR_BULLET = re.compile(r"^[ \t]+(?=(?:\*+|#+)[ \t])")


def merge_description(file_md: str, live_jira: str) -> str:
    """The file's description with JIRA's real changes applied.

    Lines that JIRA only re-formatted keep the file's own formatting (blank lines, spacing); changed, added and
    removed lines follow JIRA, so the result and JIRA's text are the same modulo formatting.
    """
    old = file_md.split("\n")
    new = jira_to_md(live_jira).split("\n")
    okeys, nkeys = _keys(old), _keys(new)
    oi = [i for i, k in enumerate(okeys) if k is not None]
    ni = [i for i, k in enumerate(nkeys) if k is not None]
    in_code, mid, inside = [], [], False  # in_code: a fence or inside a block; mid: a content line inside a block
    for line in new:
        fence = line.strip().startswith("```")
        in_code.append(inside or fence)
        mid.append(inside and not fence)
        if fence:
            inside = not inside

    def gap_before(a: int) -> List[str]:  # the blank lines in front of the a-th non-blank old line
        return old[(oi[a - 1] + 1 if a else 0):oi[a]] if a < len(oi) else []

    matcher = difflib.SequenceMatcher(None, [okeys[i] for i in oi], [nkeys[i] for i in ni], autojunk=False)
    out: List[str] = []
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        if tag == "equal":
            for a in range(a1, a2):
                out += gap_before(a) + [old[oi[a]]]
            continue
        added: List[str] = []
        for b in range(b1, b2):
            if b > b1:
                added += new[ni[b - 1] + 1:ni[b]]
            line = new[ni[b]]
            added.append(line if in_code[ni[b]] else _EDITOR_BULLET.sub("", line).rstrip())
        if not added:
            continue
        lead = gap_before(a1) if tag == "replace" else []
        if not lead and out and out[-1].strip() and not mid[ni[b1]] and not (_LISTY.match(out[-1]) and _LISTY.match(added[0])):
            lead = [""]
        out += lead + added
        if tag == "insert" and a1 < len(oi) and not gap_before(a1) and not mid[ni[b2 - 1]] and not _LISTY.match(added[-1]) and not _LISTY.match(old[oi[a1]]):
            out.append("")
    return "\n".join(out)


def read_text(path) -> Tuple[str, str]:
    raw = Path(path).read_bytes().decode("utf-8-sig")
    return raw.replace("\r\n", "\n"), "\r\n" if "\r\n" in raw else "\n"


def write_text(path, text: str, eol: str) -> None:
    Path(path).write_bytes(text.replace("\n", eol).encode("utf-8"))


def load(path, key: Optional[str] = None) -> Tuple[str, str, List[Story]]:
    """Reads a draft file. The key of a single story is the one in its file name, or --key; never a guess."""
    path = Path(path)
    if not path.is_file():
        raise DraftError(f"{path} does not exist.")
    if key:
        key = key.strip().upper()
        if not KEY_RE.fullmatch(key):
            raise DraftError(f"'{key}' is not a JIRA key like TRSC-1234.")
    named = FILE_KEY_RE.match(path.stem)
    named_key = named.group(1) if named else None
    if key and named_key and key != named_key:
        raise DraftError(f"The file name says {named_key} but --key says {key}: one of them is the wrong story.")
    text, eol = read_text(path)
    stories = parse_draft(text, key or named_key)
    if key and not stories[0].single:
        raise DraftError("--key is for single-story files; in a file with several stories the key is in each '## Story N — KEY' heading.")
    return text, eol, stories


def state_path(draft: Path) -> Path:
    return draft.parent / ".sync" / f"{draft.name}.json"


def load_state(draft: Path) -> dict:
    p = state_path(draft)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"version": 1, "stories": {}}


def save_state(draft: Path, state: dict) -> None:
    p = state_path(draft)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _backup(draft: Path) -> None:
    dest = state_path(draft).with_suffix(".bak")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(draft, dest)


def _entry(live: dict, comment_ids=None) -> dict:
    return {
        "summary": live["summary"],
        "description": live["description"],
        "synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "history_id": max([h["id"] for h in live["history"]], default=0),
        "comment_ids": sorted(comment_ids if comment_ids is not None else [c["id"] for c in live["comments"]]),
    }


# JIRA access: jira_client connects when imported, so it is imported only when JIRA is actually needed.
def _jira_client():
    import jira_client
    return jira_client


def _name(person) -> str:
    return getattr(person, "displayName", None) or "?"


def fetch_issue(key: str) -> dict:
    issue = _jira_client().jira.issue(key, expand="changelog")
    f = issue.fields
    history = [{
        "id": int(h.id), "author": _name(getattr(h, "author", None)), "created": str(h.created),
        "items": [{"field": it.field, "from": it.fromString, "to": it.toString} for it in h.items],
    } for h in issue.changelog.histories]
    comments = [{"id": str(c.id), "author": _name(c.author), "created": str(c.created), "body": norm(c.body)}
                for c in f.comment.comments]
    return {"key": key, "summary": (f.summary or "").strip(), "description": norm(f.description),
            "comments": comments, "history": sorted(history, key=lambda h: h["id"])}


def write_issue(key: str, **fields) -> None:
    _jira_client().update_issue(key, **fields)


def make_issue(**fields) -> str:
    return _jira_client().create_issue(**fields).key


@dataclass
class Report:
    story: Story
    state: str
    live: Optional[dict] = None
    base: Optional[Tuple[str, str]] = None
    new_comments: list = field(default_factory=list)
    new_history: list = field(default_factory=list)
    error: Optional[str] = None


def _selected(story: Story, only: Optional[List[str]]) -> bool:
    return not only or story.key in only or str(story.number) in only


def _pick(reports: List[Report], only: Optional[List[str]]) -> List[Report]:
    picked = [r for r in reports if _selected(r.story, only)]
    if only and not picked:
        raise DraftError(f"No story matches --only {' '.join(only)}.")
    return picked


def _label(story: Story) -> str:
    if story.single:
        return story.key or "This story"
    return f"Story {story.number}" + (f" {story.key}" if story.key else "")


def _who(r: Report) -> str:
    """The label plus JIRA's current title, so a write to the wrong story is visible at a glance."""
    title = (r.live or {}).get("summary") or ""
    if not title:
        return _label(r.story)
    return f"{_label(r.story)} ('{title if len(title) <= 60 else title[:59] + '…'}')"


def check(path, key: Optional[str] = None) -> List[Report]:
    path = Path(path)
    _, _, stories = load(path, key)
    state = load_state(path)
    reports: List[Report] = []
    dirty = False
    for story in stories:
        if not story.key:
            reports.append(Report(story, "not-created"))
            continue
        try:
            live = fetch_issue(story.key)
        except Exception as exc:  # JIRA is an external boundary: report per story and carry on
            reports.append(Report(story, "error", error=str(exc)))
            continue
        live["description"] = canon(live["description"])
        entry = state["stories"].get(story.key)
        base = (entry["summary"], entry["description"]) if entry else None
        live_content = (live["summary"], live["description"])
        status = classify(story_content(story), live_content, base)
        seen = set(entry["comment_ids"]) if entry else set()
        last = entry["history_id"] if entry else 0
        # Without a recorded sync there is nothing to compare the history with, so only comments are listed.
        reports.append(Report(story, status, live, base,
                              [c for c in live["comments"] if c["id"] not in seen],
                              [h for h in live["history"] if h["id"] > last] if entry else []))
        if status == "in-sync" and base != live_content:
            state["stories"][story.key] = _entry(live, comment_ids=seen if entry else None)
            dirty = True
    if dirty:
        save_state(path, state)
    return reports


LONG = 240  # a changed line longer than this is shown as its changed words, so that the change is never cut off


def _cut(text: str, cap: int) -> str:
    return text if len(text) <= cap else f"{text[:cap]} ... [+{len(text) - cap} more characters]"


def _words(old: str, new: str, context: int = 40) -> str:
    """A changed line on one line: the words only in the old one as [-...-], only in the new one as {+...+}, the text between shortened."""
    a, b = re.findall(r"\s+|\S+", old), re.findall(r"\s+|\S+", new)
    segs: List[list] = []  # [changed, text in the old line, text in the new line]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        seg = [tag != "equal", "".join(a[i1:i2]), "".join(b[j1:j2])]
        if seg[0] and len(segs) >= 2 and segs[-2][0] and not segs[-1][0] and not segs[-1][1].strip():
            segs[-2][1] += segs[-1][1] + seg[1]  # two changes with only spaces between them are one change
            segs[-2][2] += segs[-1][2] + seg[2]
            segs.pop()
        else:
            segs.append(seg)
    parts = []
    for n, (changed, was, now) in enumerate(segs):
        if changed:
            parts += (["[-" + was + "-]"] if was else []) + (["{+" + now + "+}"] if now else [])
        elif len(was) > 2 * context:
            head, tail = was[:context], was[-context:]
            parts.append("... " + tail if n == 0 else head + " ..." if n == len(segs) - 1 else head + " ... " + tail)
        else:
            parts.append(was)
    return "".join(parts)


def _diff(a: str, b: str, label_a: str, label_b: str, limit: int = 40) -> List[str]:
    old, new = a.splitlines(), b.splitlines()
    out: List[str] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        pairs = list(zip(old[i1:i2], new[j1:j2])) if tag == "replace" and i2 - i1 == j2 - j1 else []
        if any(max(len(x), len(y)) > LONG for x, y in pairs):
            for x, y in pairs:
                inline = _words(x, y) if max(len(x), len(y)) > LONG else ""
                if inline and len(inline) < max(len(x), len(y)):
                    out.append("   ~" + _cut(inline, 1000))
                else:
                    out += ["   -" + _cut(x, 1000), "   +" + _cut(y, 1000)]
        else:
            out += ["   -" + _cut(x, 1000) for x in old[i1:i2]] + ["   +" + _cut(y, 1000) for y in new[j1:j2]]
    shown = out[:limit] + ([f"   ... {len(out) - limit} more changed lines"] if len(out) > limit else [])
    if any(line.startswith("   ~") for line in shown):
        shown.append(f"   (~ = a long line that changed: [-only in {label_a}-] {{+only in {label_b}+}})")
    return shown


def _text(content: Tuple[str, str]) -> str:
    return f"summary: {content[0]}\n{loose(content[1])}"


def render(reports: List[Report]) -> str:
    out: List[str] = []
    for r in reports:
        out.append(f"{_label(r.story)}: {STATE_TEXT[r.state]}" + (f" ({r.error})" if r.error else ""))
        if r.live is not None:
            file_c, live_c = story_content(r.story), (r.live["summary"], r.live["description"])
            if r.state == "file-ahead":
                out += _diff(_text(live_c), _text(file_c), "JIRA", "file")
            elif r.state in ("jira-ahead", "differs"):
                out += _diff(_text(file_c), _text(live_c), "file", "JIRA")
            elif r.state == "conflict":
                out.append("   changed in the file:")
                out += _diff(_text(r.base), _text(file_c), "last sync", "file")
                out.append("   changed in JIRA:")
                out += _diff(_text(r.base), _text(live_c), "last sync", "JIRA")
        for h in r.new_history:
            what = "; ".join("description edited" if i["field"] == "description" else f"{i['field']}: {i['from']!r} -> {i['to']!r}"
                             for i in h["items"])
            out.append(_cut(f"   JIRA change {h['created'][:16]} by {h['author']}: {what}", 400))
        for c in r.new_comments:
            out.append(f"   new comment {c['id']} {c['created'][:16]} by {c['author']}:")
            out += ["      | " + line for line in _cut(c["body"], 3000).splitlines()]
    return "\n".join(out)


def pull(path, apply: bool = False, force: bool = False, only: Optional[List[str]] = None, key: Optional[str] = None) -> List[str]:
    path = Path(path)
    out: List[str] = []
    todo: List[Report] = []
    for r in _pick(check(path, key), only):
        if r.state == "jira-ahead" or (force and r.state in ("conflict", "differs")):
            todo.append(r)
        else:
            out.append(f"{_label(r.story)}: nothing to pull ({STATE_TEXT[r.state]})")
    for r in todo:
        out.append(f"{_who(r)}: {'pulling' if apply else 'would pull'} JIRA's text into the file")
        out += _diff(_text(story_content(r.story)), _text((r.live["summary"], r.live["description"])), "file", "JIRA")
    if apply and todo:
        text, eol = read_text(path)
        lines = text.split("\n")
        for r in sorted(todo, key=lambda r: r.story.desc_start, reverse=True):
            lines[r.story.desc_start:r.story.desc_end] = merge_description(r.story.description_md, r.live["description"]).split("\n")
            lines[r.story.summary_line] = r.live["summary"]
        _backup(path)
        write_text(path, "\n".join(lines), eol)
        out += _verify(path, todo, "pull", key)
    return out


def push(path, apply: bool = False, force: bool = False, only: Optional[List[str]] = None, key: Optional[str] = None) -> List[str]:
    path = Path(path)
    out: List[str] = []
    todo: List[Report] = []
    for r in _pick(check(path, key), only):
        if r.state == "file-ahead" or (force and r.state in ("conflict", "differs")):
            todo.append(r)
        else:
            out.append(f"{_label(r.story)}: nothing to push ({STATE_TEXT[r.state]})")
    for r in todo:
        summary, description = story_content(r.story)
        changed = {}
        if summary != r.live["summary"]:
            changed["summary"] = summary
        if loose(description) != loose(r.live["description"]):
            changed["description"] = description
        out.append(f"{_who(r)}: {'pushing' if apply else 'would push'} {' and '.join(changed) or 'nothing'} to JIRA")
        out += _diff(_text((r.live["summary"], r.live["description"])), _text((summary, description)), "JIRA", "file")
        if apply and changed:
            write_issue(r.story.key, **changed)
    if apply and todo:
        out += _verify(path, todo, "push", key)
    return out


def _verify(path: Path, done: List[Report], action: str, key: Optional[str] = None) -> List[str]:
    now = {r.story.number: r for r in check(path, key)}
    out = []
    for r in done:
        after = now.get(r.story.number)
        ok = after is not None and after.state == "in-sync"
        out.append(f"{_label(r.story)}: {action} verified, file and JIRA are in sync" if ok
                   else f"{_label(r.story)}: WARNING after {action} the file and JIRA still differ ({STATE_TEXT.get(after.state) if after else 'story not found'})")
    return out


def _resolve_epic(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    resolved = resolve_epic_alias(f"epic: {value}").split(":", 1)[1].strip()
    return resolved if KEY_RE.fullmatch(resolved) else None


def _save_copy(path: Path, story: Story, key: str) -> List[str]:
    """A single story that was just created gets a copy named after its key, which is the file to sync from now on."""
    copy = path.with_name(f"{key}-{slugify(story.summary)}.md")
    if copy.exists():
        return [f"The draft was not saved as a named copy because {copy.name} already exists; "
                f"save it under a name that starts with {key} to keep it in sync."]
    shutil.copyfile(path, copy)
    return [f"Draft saved as {copy.name}; use that file from now on ({path.name} stays as it is)."] + \
        _verify(copy, [Report(replace(story, key=key), "not-created")], "create")


def create(path, apply: bool = False, only: Optional[List[str]] = None, key: Optional[str] = None) -> List[str]:
    if key:
        raise DraftError("--key names an existing story; create makes new ones.")
    path = Path(path)
    text, eol, stories = load(path)
    if stories[0].single and stories[0].key:
        raise DraftError(f"{path.name} is linked to {stories[0].key} by its file name, so there is nothing to create; "
                         f"use check, pull or push for it.")
    single = stories[0].single
    plans, out, problems = [], [], 0
    for s in stories:
        if s.key or not _selected(s, only):
            continue
        epic = _resolve_epic(s.fields.get("epic"))
        comps = [c.strip() for c in s.fields.get("component", "").split(",") if c.strip()]
        issues = []
        if epic is None:
            issues.append("needs an epic: line with an epic key or a known alias (epic_aliases.py)")
        if not comps:
            issues.append("needs a component: line")
        if issues:
            problems += 1
            out.append(f"{_label(s)}: cannot be created, " + "; ".join(issues))
            continue
        digits = re.search(r"\d+", s.fields.get("points", ""))
        fields = {"summary": s.summary, "description": story_content(s)[1], "issue_type": s.fields.get("issue_type") or "Story",
                  "epic_link": epic, "component": comps[0]}
        if digits:
            fields["story_points"] = int(digits.group())
        plans.append((s, fields, comps))
        line = (f"{_label(s)}: {'creating' if apply else 'would create'} {fields['issue_type']} '{s.summary}' "
                f"(epic {epic}, {'components' if len(comps) > 1 else 'component'} {', '.join(comps)}"
                + (f", {fields['story_points']} points" if digits else "") + ")")
        if single:
            line += f" and save the draft as <KEY>-{slugify(s.summary)}.md"
        out.append(line)
    if problems:
        return out + ["Nothing was created: fix the stories above first (all or none)."]
    if not plans:
        return ["Nothing to create: " + ("no story without a key matches --only." if only else "every story already has a JIRA key.")]
    if not apply:
        return out
    lines = text.split("\n")
    done: List[Tuple[Story, str]] = []
    failure: Optional[str] = None
    for s, fields, comps in plans:
        try:
            new_key = make_issue(**fields)
        except Exception as exc:  # JIRA is an external boundary: keep the keys of what was created
            failure = f"{_label(s)}: NOT created, JIRA refused it ({exc})"
            break
        done.append((s, new_key))
        out.append(f"{_label(s)}: created {new_key}")
        if len(comps) > 1:
            try:
                write_issue(new_key, fields={"components": [{"name": c} for c in comps]})
            except Exception as exc:
                out.append(f"{new_key}: created with the component {comps[0]} only, JIRA refused the others ({exc}); add them in JIRA")
        if not s.single:
            lines[s.heading_line] = f"## Story {s.number} — {s.heading_rest} — {new_key}" if s.heading_rest else f"## Story {s.number} — {new_key}"
    if done and not single:
        _backup(path)
        write_text(path, "\n".join(lines), eol)
        out += _verify(path, [Report(replace(s, key=k), "not-created") for s, k in done], "create")
    if done and single:
        out += _save_copy(path, done[0][0], done[0][1])
    if failure:
        raise DraftError("\n".join(out + [
            failure,
            "The stories created before it are in JIRA" + ("" if single else " and their keys are in the file")
            + "; fix the cause and run create again, it only creates the stories that have no key yet."]))
    return out


def ack(path, only: Optional[List[str]] = None, key: Optional[str] = None) -> List[str]:
    path = Path(path)
    reports = _pick(check(path, key), only)
    state = load_state(path)
    out = []
    for r in reports:
        entry = state["stories"].get(r.story.key) if r.story.key else None
        if r.live is None or entry is None:
            continue
        entry["comment_ids"] = sorted(c["id"] for c in r.live["comments"])
        entry["history_id"] = max([h["id"] for h in r.live["history"]], default=0)
        out.append(f"{_label(r.story)}: current comments and changes marked as seen")
    save_state(path, state)
    return out or ["Nothing to acknowledge."]


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass  # captured or already-used streams cannot change encoding
    p = argparse.ArgumentParser(description="Keep a draft file (one story or several) and its JIRA stories in sync.")
    p.add_argument("command", choices=["check", "pull", "push", "create", "ack"])
    p.add_argument("draft")
    p.add_argument("--apply", action="store_true", help="write (the default is a dry run)")
    p.add_argument("--force", action="store_true", help="pull/push also when both sides changed or this file was never synced with the story")
    p.add_argument("--only", nargs="+", metavar="KEY_OR_NUMBER")
    p.add_argument("--key", metavar="KEY", help="the JIRA key of a single-story file whose name has none (e.g. item.md)")
    a = p.parse_args(argv)
    try:
        if a.command == "check":
            print(render(_pick(check(a.draft, a.key), a.only)))
        elif a.command == "ack":
            print("\n".join(ack(a.draft, a.only, a.key)))
        elif a.command == "create":
            print("\n".join(create(a.draft, a.apply, a.only, a.key)))
        else:
            print("\n".join((pull if a.command == "pull" else push)(a.draft, a.apply, a.force, a.only, a.key)))
            if not a.apply:
                print("Dry run only: nothing was written. Add --apply to write.")
    except DraftError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
