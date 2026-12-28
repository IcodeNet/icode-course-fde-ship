"""Tests for step 3.4. A recorded, invented pull request read as data: no GitHub, no git and no network."""

import pytest
from scan import Finding

from main import Allowed, Commit, allowlist_problems, commits_in, fingerprint, gate, load, scan_commits

S1, S2, S3 = "1f3a" * 10, "2b4c" * 10, "3c5d" * 10
FIXTURE = 'MODEL_API_KEY = "sk-test-0000"\n'
TAIL = "A later commit that removes it does not unshare it: change it at the service that issued it."


def pull():
    recorded = load("pull-request.json")
    return [Commit.model_validate(commit) for commit in recorded["commits"]], recorded


def allowed():
    return [Allowed.model_validate(entry) for entry in load("allowlist.json")["allowed"]]


def entry(path="tests/test_settings.py", owner="IT manager", reason="an invented key", text=FIXTURE):
    found = Finding(path=path, line=1, rule="secret-setting", name="MODEL_API_KEY")
    return Allowed(fingerprint=fingerprint(path, text, found), path=path, reason=reason, owner=owner)


# commits_in: what git rev-list printed.


def test_the_recorded_rev_list_gives_the_commits_oldest_first():
    commits, recorded = pull()
    assert commits_in(recorded["rev_list"]) == [S1, S2, S3] == [commit.sha for commit in commits]


def test_blank_lines_and_spaces_are_ignored():
    assert commits_in(f"\n  {S1}  \n\n{S2}\r\n") == [S1, S2]
    assert commits_in("") == []


def test_anything_but_a_full_sha_is_refused_by_line_number():
    for text, number in ((f"{S1}\n{S1[:12]}", 2), ("fatal: bad revision", 1), (f"{S1.upper()}", 1), (f"{S1}0", 1)):
        with pytest.raises(ValueError) as refused:
            commits_in(text)
        assert str(refused.value) == f"Line {number} is not a commit SHA.", text


# scan_commits: every commit, not only the last.


def test_every_commit_is_scanned_and_a_secret_removed_later_is_still_found():
    commits, _ = pull()
    hits = scan_commits(commits)
    assert [(hit.sha, hit.finding.path, hit.finding.line, hit.finding.rule) for hit in hits] == [
        (S1, "tests/test_settings.py", 1, "secret-setting"),
        (S2, ".env", 0, "env-file"),
        (S2, ".env", 1, "url-password"),
        (S2, "intake/config.yaml", 1, "secret-setting"),
    ]


def test_the_last_commit_alone_looks_clean():
    commits, _ = pull()
    assert [hit.finding.path for hit in scan_commits(commits[-1:])] == []


def test_a_finding_brought_in_once_is_named_by_its_first_commit_only():
    same = {"intake/config.yaml": "model_api_key: acme-pilot-not-a-real-key\n"}
    moved = {"intake/config.yaml": "log_level: info\nmodel_api_key: acme-pilot-not-a-real-key\n"}
    hits = scan_commits([Commit(sha=S1, files=same), Commit(sha=S2, files=same), Commit(sha=S3, files=moved)])
    assert [(hit.sha, hit.finding.line) for hit in hits] == [(S1, 1)]


def test_a_changed_value_is_a_new_finding():
    first = {"intake/config.yaml": "model_api_key: acme-pilot-not-a-real-key\n"}
    second = {"intake/config.yaml": "model_api_key: acme-pilot-another-key\n"}
    hits = scan_commits([Commit(sha=S1, files=first), Commit(sha=S2, files=second)])
    assert [hit.sha for hit in hits] == [S1, S2]


def test_files_in_a_commit_go_by_path_and_a_deleted_file_has_no_findings():
    files = {"z.env.yaml": "db_password: acme-x\n", "a.yaml": "api_key: acme-y\n", ".env": None}
    hits = scan_commits([Commit(sha=S1, files=files)])
    assert [hit.finding.path for hit in hits] == ["a.yaml", "z.env.yaml"]


def test_a_fingerprint_holds_no_secret():
    commits, _ = pull()
    for hit in scan_commits(commits):
        assert "acme" not in hit.fingerprint and len(hit.fingerprint) == 64


# allowlist_problems: an owner, a reason, and a test file.


def test_the_firms_allow_list_has_no_problems():
    assert allowlist_problems(allowed()) == []


def test_an_entry_needs_an_owner_a_reason_and_a_test_file():
    entries = [entry(owner=" "), entry(reason=""), entry(path="intake/config.yaml"), entry(path="fixtures/x.py")]
    assert allowlist_problems(entries) == [
        "allow-list entry 1: no owner.",
        "allow-list entry 2: no reason.",
        "allow-list entry 3: intake/config.yaml is not a test file; only invented test values may be allowed.",
    ]


def test_every_problem_of_one_entry_in_order():
    assert allowlist_problems([entry(path="src/tests/x.py", owner="", reason=" ")]) == [
        "allow-list entry 1: no owner.",
        "allow-list entry 1: no reason.",
        "allow-list entry 1: src/tests/x.py is not a test file; only invented test values may be allowed.",
    ]


# gate: what fails the check.


def test_the_pull_request_fails_on_the_secrets_its_second_commit_shared():
    commits, _ = pull()
    assert gate(scan_commits(commits), allowed()) == [
        f"2b4c2b4c2b4c .env: a .env file is committed. {TAIL}",
        f"2b4c2b4c2b4c .env:1: a password inside a URL. {TAIL}",
        f"2b4c2b4c2b4c intake/config.yaml:1: a value for model_api_key. {TAIL}",
    ]


def test_without_the_allow_list_the_test_value_fails_too():
    commits, _ = pull()
    assert (
        gate(scan_commits(commits), [])[0]
        == f"1f3a1f3a1f3a tests/test_settings.py:1: a value for MODEL_API_KEY. {TAIL}"
    )


def test_an_entry_covers_only_its_own_fingerprint_and_path():
    commits, _ = pull()
    other_value = entry(text='MODEL_API_KEY = "sk-test-1111"\n')
    other_path = Allowed(**{**entry().model_dump(), "path": "tests/other.py"})
    for wrong in (other_value, other_path):
        assert len(gate(scan_commits(commits), [wrong])) == 4


def test_an_entry_with_a_problem_covers_nothing():
    commits, _ = pull()
    assert len(gate(scan_commits(commits), [entry(owner="")])) == 4
    assert len(gate(scan_commits(commits), [entry(reason=" ")])) == 4


def test_no_line_holds_a_secret():
    commits, _ = pull()
    for line in gate(scan_commits(commits), []):
        assert "acme-demo-not-a-real-password" not in line and "acme-pilot" not in line and "sk-test" not in line
