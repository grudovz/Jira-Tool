"""Reads and safely edits the live text of a JIRA issue, for stories that have no draft file (those use /syncdraft).

Run from "test 1":
    python jira_edit.py changelog KEY [--field NAME ...] [--since YYYY-MM-DD] [--full]
        Who changed what and when: one entry per changed field, oldest first. Text fields (description,
        summary) show a diff of the change; --full prints the whole new text instead.
    python jira_edit.py raw KEY [--field description|summary]
        The field's current text in JIRA wiki markup, with its hash and line endings, to copy exact text from.
    python jira_edit.py replace KEY EDITS_FILE [--field description|summary] [--apply --expect HASH]
        Applies the replacements in EDITS_FILE to the live text. Each OLD text must match exactly once, in
        order. Without --apply it only prints the live hash and the diff. With --apply it writes only if
        the live text still has the hash from the dry run (--expect), keeps the field's line endings
        (JIRA stores CRLF), and reads the result back to verify it.

EDITS_FILE holds one or more blocks (no escaping needed):
    <<<<<<< OLD
    exact text to find
    =======
    text to put instead
    >>>>>>> NEW
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import re
import sys
from pathlib import Path

TEXT_FIELDS = ("description", "summary")
OLD, MID, NEW = "<<<<<<< OLD", "=======", ">>>>>>> NEW"


class EditError(Exception):
    pass


# JIRA access: jira_client connects when imported, so it is imported only when JIRA is actually needed.
def _jira_client():
    import jira_client
    return jira_client


def fetch_issue(key: str, changelog: bool = False):
    jc = _jira_client()
    return jc.jira.issue(key, expand="changelog") if changelog else jc.get_issue(key)


def write_field(key: str, field: str, value: str) -> None:
    _jira_client().update_issue(key, **{field: value})


# ---------- text helpers ----------

def text_hash(raw: str) -> str:
    """sha256 of the text exactly as JIRA returns it (line endings included), first 12 hex digits."""
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()[:12]


def to_lf(text: str) -> str:
    return (text or "").replace("\r\n", "\n")


def unified(old: str, new: str, label: str, context: int = 2) -> str:
    lines = difflib.unified_diff(to_lf(old).split("\n"), to_lf(new).split("\n"),
                                 f"{label} (before)", f"{label} (after)", n=context, lineterm="")
    return "\n".join(lines)


def parse_edits(text: str) -> list:
    """The OLD/NEW blocks of an edits file, as (old, new) pairs."""
    edits, state, old, new = [], None, [], []
    for line in to_lf(text).split("\n"):
        if line == OLD and state is None:
            state, old, new = "old", [], []
        elif line == MID and state == "old":
            state = "new"
        elif line == NEW and state == "new":
            if not "\n".join(old):
                raise EditError(f"edit {len(edits) + 1}: the OLD text is empty")
            edits.append(("\n".join(old), "\n".join(new)))
            state = None
        elif state == "old":
            old.append(line)
        elif state == "new":
            new.append(line)
        elif line.strip():
            raise EditError(f"text outside an edit block: {line[:60]!r}")
    if state is not None:
        raise EditError("the last edit block is not closed with >>>>>>> NEW")
    if not edits:
        raise EditError("the edits file has no edit blocks")
    return edits


def apply_edits(text_lf: str, edits: list) -> str:
    for n, (old, new) in enumerate(edits, 1):
        count = text_lf.count(old)
        if count != 1:
            raise EditError(f"edit {n}: the OLD text matches {count} times, it must match exactly once: {old[:60]!r}")
        text_lf = text_lf.replace(old, new)
    return text_lf


# ---------- commands ----------

def raw(key: str, field: str = "description") -> str:
    value = _field(fetch_issue(key), field)
    endings = "CRLF" if "\r\n" in value else "LF"
    return f"{key} {field}: hash {text_hash(value)}, {endings} line endings, {len(to_lf(value).splitlines())} lines\n\n{to_lf(value)}"


def _field(issue, field: str) -> str:
    if field not in TEXT_FIELDS:
        raise EditError(f"only {', '.join(TEXT_FIELDS)} can be edited here")
    return getattr(issue.fields, field) or ""


def replace(key: str, edits_text: str, field: str = "description", apply: bool = False, expect: str | None = None) -> str:
    live = _field(fetch_issue(key), field)
    live_hash, crlf = text_hash(live), "\r\n" in live
    new_lf = apply_edits(to_lf(live), parse_edits(edits_text))
    diff = unified(live, new_lf, f"{key} {field}")
    if not diff:
        return f"{key} {field}: hash {live_hash}. The edits change nothing."
    if not apply:
        return (f"{key} {field}: live hash {live_hash}\n\n{diff}\n\n"
                f"Dry run: nothing was written. To write it: --apply --expect {live_hash}")
    if not expect:
        raise EditError(f"--apply needs --expect <hash> from the dry run (the live hash is {live_hash})")
    if expect != live_hash:
        raise EditError(f"{key} {field} changed since the dry run (live hash {live_hash}, expected {expect}): "
                        "run the dry run again and check the diff")
    write_field(key, field, new_lf.replace("\n", "\r\n") if crlf else new_lf)
    stored = to_lf(_field(fetch_issue(key), field))
    if stored != new_lf:
        raise EditError(f"{key} {field} was written, but the text read back differs from what was sent:\n"
                        + unified(new_lf, stored, f"{key} {field} sent vs stored"))
    return f"{diff}\n\nUpdated {key} {field} and verified it (new hash {text_hash(_field(fetch_issue(key), field))})."


def history_entries(issue, fields=None, since: str | None = None) -> list:
    """One dict per changed field, oldest first: created, author, field, from, to."""
    wanted = {f.casefold() for f in fields} if fields else None
    entries = []
    for h in sorted(issue.changelog.histories, key=lambda h: int(h.id)):
        created = str(h.created)
        if since and created[:10] < since:
            continue
        author = getattr(getattr(h, "author", None), "displayName", None) or "?"
        for it in h.items:
            if wanted and it.field.casefold() not in wanted:
                continue
            entries.append({"created": created, "author": author, "field": it.field,
                            "from": it.fromString, "to": it.toString})
    return entries


def _when(created: str) -> str:
    m = re.match(r"(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})", created)
    return f"{m.group(1)} {m.group(2)}" if m else created


def render_changelog(issue, entries, full: bool = False) -> str:
    f = issue.fields
    reporter = getattr(getattr(f, "reporter", None), "displayName", None) or "?"
    out = [f"{issue.key}: created {_when(str(f.created))} by {reporter}; {len(entries)} change{'s' if len(entries) != 1 else ''}"]
    for e in entries:
        out += ["", f"{_when(e['created'])} — {e['author']} — {e['field']}"]
        if e["field"].casefold() in TEXT_FIELDS:
            out.append(to_lf(e["to"] or "") if full else (unified(e["from"] or "", e["to"] or "", e["field"]) or "(no text change)"))
        else:
            out.append(f"  {e['from'] or '(empty)'} → {e['to'] or '(empty)'}")
    return "\n".join(out)


def changelog(key: str, fields=None, since: str | None = None, full: bool = False) -> str:
    issue = fetch_issue(key, changelog=True)
    return render_changelog(issue, history_entries(issue, fields, since), full)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass  # captured or already-used streams cannot change encoding
    p = argparse.ArgumentParser(description="Read and safely edit the live text of a JIRA issue.")
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("changelog")
    c.add_argument("key")
    c.add_argument("--field", nargs="+", metavar="NAME")
    c.add_argument("--since", metavar="YYYY-MM-DD")
    c.add_argument("--full", action="store_true")
    r = sub.add_parser("raw")
    r.add_argument("key")
    r.add_argument("--field", default="description", choices=TEXT_FIELDS)
    e = sub.add_parser("replace")
    e.add_argument("key")
    e.add_argument("edits_file")
    e.add_argument("--field", default="description", choices=TEXT_FIELDS)
    e.add_argument("--apply", action="store_true", help="write (the default is a dry run)")
    e.add_argument("--expect", metavar="HASH", help="the live hash printed by the dry run")
    a = p.parse_args(argv)
    try:
        if a.command == "changelog":
            print(changelog(a.key, a.field, a.since, a.full))
        elif a.command == "raw":
            print(raw(a.key, a.field))
        else:
            print(replace(a.key, Path(a.edits_file).read_text(encoding="utf-8"), a.field, a.apply, a.expect))
    except EditError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
