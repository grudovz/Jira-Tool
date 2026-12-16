"""Checks the repository before a push: run it after committing and before every `git push`. It never pushes.

Run from anywhere:
    python "test 1/pre_push.py"

Checks, each reported as OK or FAIL:
- the remote has no commits this branch doesn't have (it fetches first, but never pulls or rebases);
- the outgoing changes (everything in the index that the upstream branch doesn't have, so unpushed commits
  and anything staged) contain no value from test 1/.env and no host from a URL in it. Only the variable
  name and the place are printed, never the value, because the repository is public;
- the Python tests (pytest in test 1) and the Node tests (node --test on test 1/tests/*.test.mjs) pass.
Files that are changed but not staged, or untracked, are listed: they are not part of the push.
Exit code 0 when every check passes, 1 otherwise.
"""
from __future__ import annotations

import io
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MIN_SECRET_LENGTH = 8  # shorter values (a PI number such as 26.4) would match ordinary text


def run(cmd, cwd=ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")


# ---------- secrets from .env ----------

def parse_env(text: str) -> dict:
    """The .env values, read with python-dotenv like jira_client.py does (empty values as "")."""
    return {name: value or "" for name, value in dotenv_values(stream=io.StringIO(text)).items()}


def needles(env: dict) -> list:
    """(label, text) pairs to look for: each long-enough value, and the host of each URL value."""
    found = []
    for name, value in env.items():
        if len(value) >= MIN_SECRET_LENGTH:
            found.append((name, value))
        if re.match(r"https?://", value):
            host = urlsplit(value).hostname or ""
            if len(host) >= MIN_SECRET_LENGTH and host != value:
                found.append((f"{name} (host)", host))
    return found


def scan_diff(diff: str, looks_for: list) -> list:
    """Places where an added line holds one of the needles: (label, file, line number). Never the value."""
    hits, path, line_no = [], None, 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            line_no = int(m.group(1)) - 1 if m else 0
        elif line.startswith("+"):
            line_no += 1
            for label, text in looks_for:
                if text in line:
                    hits.append((label, path, line_no))
        elif not line.startswith("-"):
            line_no += 1
    return hits


# ---------- tests ----------

def python_tests() -> tuple:
    venv = HERE / ".venv" / "Scripts" / "python.exe"
    python = str(venv) if venv.exists() else sys.executable
    r = run([python, "-m", "pytest", "-q"], cwd=HERE)
    summary = (r.stdout.strip().splitlines() or ["no output"])[-1]
    return r.returncode == 0, summary


def node_tests() -> tuple:
    files = sorted(str(p.relative_to(HERE)) for p in (HERE / "tests").glob("*.test.mjs"))
    if not files:
        return True, "no Node tests"
    r = run(["node", "--test", *files], cwd=HERE)
    counts = dict(re.findall(r"^ℹ (pass|fail) (\d+)", r.stdout, re.M))
    return r.returncode == 0, f"{counts.get('pass', '?')} passed, {counts.get('fail', '?')} failed"


# ---------- the check ----------

def check() -> tuple:
    lines, ok = [], True

    def report(passed: bool, text: str):
        nonlocal ok
        ok &= passed
        lines.append(f"{'OK  ' if passed else 'FAIL'} {text}")

    fetch = run(["git", "fetch", "-q"])
    upstream = run(["git", "rev-parse", "--abbrev-ref", "@{u}"]).stdout.strip()
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    if fetch.returncode != 0 or not upstream:
        report(False, f"could not fetch, or {branch} has no upstream branch")
        return ok, lines
    behind = int(run(["git", "rev-list", "--count", "HEAD..@{u}"]).stdout.strip() or 0)
    ahead = int(run(["git", "rev-list", "--count", "@{u}..HEAD"]).stdout.strip() or 0)
    staged = [f for f in run(["git", "diff", "--cached", "--name-only"]).stdout.splitlines() if f]
    report(behind == 0, f"{upstream} has {behind} commit(s) that {branch} doesn't" + ("" if behind == 0 else ": pull or rebase first"))
    lines.append(f"     outgoing: {ahead} commit(s) ahead of {upstream}, {len(staged)} staged file(s)")

    env_file = HERE / ".env"
    env = parse_env(env_file.read_text(encoding="utf-8")) if env_file.exists() else {}
    hits = scan_diff(run(["git", "diff", "--cached", "@{u}"]).stdout, needles(env))
    if env:
        report(not hits, "no value or host from test 1/.env in the outgoing changes" if not hits else
               "values from test 1/.env in the outgoing changes: " + "; ".join(f"{label} in {path}:{n}" for label, path, n in hits))
    else:
        report(False, "test 1/.env not found, so the outgoing changes could not be checked for internal values")

    passed, summary = python_tests()
    report(passed, f"Python tests: {summary}")
    passed, summary = node_tests()
    report(passed, f"Node tests: {summary}")

    unstaged = [f for f in run(["git", "diff", "--name-only"]).stdout.splitlines() if f]
    untracked = [f for f in run(["git", "ls-files", "--others", "--exclude-standard"]).stdout.splitlines() if f]
    if unstaged or untracked:
        lines.append("     not part of the push: " + ", ".join(unstaged + [f"{f} (untracked)" for f in untracked]))
    lines.append("PRE-PUSH OK" if ok else "PRE-PUSH FAILED: fix the FAIL lines before pushing")
    return ok, lines


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    ok, lines = check()
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
