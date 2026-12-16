import pre_push as pp

ENV = """# comment line
JIRA_URL=https://jira.internal.example/agile
JIRA_API_TOKEN="abcdef1234567890"
SYSTEM_DEMOS_PI=26.4
NLT_PLAYGROUND_PASSWORD='p@ss w0rd!'   # trailing comment
EMPTY=
"""


def test_parse_env_strips_quotes_and_comments():
    env = pp.parse_env(ENV)
    assert env["JIRA_API_TOKEN"] == "abcdef1234567890"
    assert env["NLT_PLAYGROUND_PASSWORD"] == "p@ss w0rd!"
    assert env["EMPTY"] == "" and "comment" not in " ".join(env)


def test_needles_skip_short_values_and_add_url_hosts():
    labels = dict((label, text) for label, text in pp.needles(pp.parse_env(ENV)))
    assert labels["JIRA_URL (host)"] == "jira.internal.example"
    assert "JIRA_API_TOKEN" in labels and "NLT_PLAYGROUND_PASSWORD" in labels
    assert "SYSTEM_DEMOS_PI" not in labels and "EMPTY" not in labels


DIFF = """diff --git a/CLAUDE.md b/CLAUDE.md
--- a/CLAUDE.md
+++ b/CLAUDE.md
@@ -10,3 +10,4 @@ heading
 context line
-removed line with jira.internal.example
+added line with jira.internal.example in it
+clean added line
diff --git a/new.py b/new.py
--- /dev/null
+++ b/new.py
@@ -0,0 +1,2 @@
+TOKEN = "abcdef1234567890"
+print("ok")
"""


def test_scan_diff_finds_added_lines_only_with_file_and_line():
    hits = pp.scan_diff(DIFF, pp.needles(pp.parse_env(ENV)))
    assert hits == [("JIRA_URL (host)", "CLAUDE.md", 11), ("JIRA_API_TOKEN", "new.py", 1)]


def test_scan_results_never_contain_the_values():
    env = pp.parse_env(ENV)
    hits = pp.scan_diff(DIFF, pp.needles(env))
    report = " ".join(" ".join(map(str, h)) for h in hits)
    for value in ("abcdef1234567890", "jira.internal.example", "p@ss w0rd!"):
        assert value not in report
