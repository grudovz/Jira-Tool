"""
Chains the paste path's parsing steps of /create into a single call:
resolve_epic_alias -> parse_issue -> (if Bug) parse_bug_description.

Each step is an existing function from epic_aliases.py, story_parser.py, and
bug_parser.py — this module only calls them, it doesn't reimplement or change
their behavior.

Text is returned as pasted: no capitalization or heading-bolding step, because
those rewrote JIRA markup at the start of a paragraph ({code}, {{x}}, [~user]).
"""
import json
import sys

from epic_aliases import resolve_epic_alias
from story_parser import parse_issue
from bug_parser import parse_bug_description


def prepare_issue(raw_text: str) -> dict:
    """
    Returns the parsed issue fields plus a `bug_format_applied` flag:
    - True: issue_type is Bug and the description was reformatted
    - False: issue_type is Bug but the description didn't match the expected
      Steps/blank-line/expected-result shape, so it was left as parsed
    - None: issue_type is not Bug, no reformat attempted
    """
    parsed = parse_issue(resolve_epic_alias(raw_text))

    bug_format_applied = None
    if (parsed.get("issue_type") or "").lower() == "bug" and parsed.get("description") is not None:
        reformatted = parse_bug_description(parsed["description"])
        if reformatted is not None:
            parsed["description"] = reformatted
            bug_format_applied = True
        else:
            bug_format_applied = False

    parsed["bug_format_applied"] = bug_format_applied
    return parsed


if __name__ == "__main__":
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        raw = f.read()
    print(json.dumps(prepare_issue(raw), indent=2))
