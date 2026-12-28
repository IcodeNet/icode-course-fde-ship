"""Step 3.4: secret scanning in CI. Step 0.2's scan, given as scan.py, run over every commit of a pull request, with
an allow-list of reviewed, invented test values.

Everything here reads a recorded pull request beside this file: no GitHub, no git and no network. Run it with
`python main.py`.
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from scan import RULES, Finding, find_secrets

HERE = Path(__file__).parent

FULL_SHA = re.compile(r"[0-9a-f]{40}")
# Where an allowed value may live: test files, which hold invented values on purpose.
TEST_FOLDERS = ("tests/", "fixtures/")


class Commit(BaseModel):
    """One commit of the pull request: its SHA, and each file it adds or changes with its whole new text, or None for
    a file it deletes."""

    sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    files: dict[str, str | None]


class Hit(BaseModel):
    """A finding in one commit, with the fingerprint that names it without its secret."""

    sha: str
    finding: Finding
    fingerprint: str


class Allowed(BaseModel):
    """A reviewed exception: the finding with this fingerprint, in this file, is an invented test value."""

    fingerprint: str
    path: str
    reason: str
    owner: str


def load(name: str) -> dict[str, Any]:
    """A recorded JSON file beside this one."""
    recorded: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return recorded


def fingerprint(path: str, text: str, finding: Finding) -> str:
    """A name for a finding that does not write its secret down: the SHA-256 of its rule, its path and the text of
    its line (the path alone for a finding about the whole file, line 0). The same line in another commit, or moved
    to another line number, has the same fingerprint; a changed value has another. With no salt, a guessed line can be
    hashed and compared, so it hides an invented test value, not a real secret."""
    line = text.splitlines()[finding.line - 1] if finding.line else ""
    return hashlib.sha256(f"{finding.rule}\0{path}\0{line}".encode()).hexdigest()


def commits_in(rev_list: str) -> list[str]:
    """The commits `git rev-list --reverse <base>..<head>` printed, oldest first: one SHA per line.

    Blank lines and spaces around a SHA are ignored. Any other line raises ValueError "Line <n> is not a commit SHA."
    (counting from 1), which never repeats the line.
    """
    found: list[str] = []
    for number, line in enumerate(rev_list.splitlines(), start=1):
        sha = line.strip()
        if not sha:
            continue
        if not FULL_SHA.fullmatch(sha):
            raise ValueError(f"Line {number} is not a commit SHA.")
        found.append(sha)
    return found


def scan_commits(commits: list[Commit]) -> list[Hit]:
    """Every finding in every commit of the pull request, commit by commit in the order given, file by file by path in
    alphabetical order, then in find_secrets's order.

    A deleted file (None) has no findings. A finding whose fingerprint an earlier commit already gave is not repeated:
    the first commit that brought it in is the one named.
    """
    hits: list[Hit] = []
    seen: set[str] = set()
    for commit in commits:
        for path in sorted(commit.files):
            text = commit.files[path]
            if text is None:
                continue
            for finding in find_secrets(path, text):
                mark = fingerprint(path, text, finding)
                if mark not in seen:
                    seen.add(mark)
                    hits.append(Hit(sha=commit.sha, finding=finding, fingerprint=mark))
    return hits


def allowlist_problems(allowlist: list[Allowed]) -> list[str]:
    """What is wrong with each allow-list entry, numbered from 1, in this order for each:

    - an owner that is empty or only spaces: "allow-list entry <n>: no owner."
    - a reason that is empty or only spaces: "allow-list entry <n>: no reason."
    - a path that does not start with one of TEST_FOLDERS: "allow-list entry <n>: <path> is not a test file; only
      invented test values may be allowed."
    """
    problems: list[str] = []
    for number, entry in enumerate(allowlist, start=1):
        if not entry.owner.strip():
            problems.append(f"allow-list entry {number}: no owner.")
        if not entry.reason.strip():
            problems.append(f"allow-list entry {number}: no reason.")
        if not entry.path.startswith(TEST_FOLDERS):
            problems.append(
                f"allow-list entry {number}: {entry.path} is not a test file; only invented test values may be allowed."
            )
    return problems


def gate(hits: list[Hit], allowlist: list[Allowed]) -> list[str]:
    """The lines that fail the check, one per hit no valid allow-list entry covers, in the order of `hits`.

    An entry is valid when allowlist_problems finds nothing wrong with it alone, and it covers a hit with the same
    fingerprint and the same path. Each line is:

    "<first 12 characters of the SHA> <where>: <what>. A later commit that removes it does not unshare it: change it
    at the service that issued it."

    where <where> is the path for a finding about the whole file (line 0) and "<path>:<line>" otherwise, and <what> is
    the finding's text in RULES with its setting's name in place of {name}. A line never holds the secret.
    """
    valid = {(entry.fingerprint, entry.path) for entry in allowlist if not allowlist_problems([entry])}
    lines: list[str] = []
    for hit in hits:
        if (hit.fingerprint, hit.finding.path) in valid:
            continue
        found = hit.finding
        where = found.path if found.line == 0 else f"{found.path}:{found.line}"
        what = RULES[found.rule].format(name=found.name)
        lines.append(
            f"{hit.sha[:12]} {where}: {what}. A later commit that removes it does not unshare it: "
            "change it at the service that issued it."
        )
    return lines


if __name__ == "__main__":
    pull = load("pull-request.json")
    commits = [Commit.model_validate(commit) for commit in pull["commits"]]
    assert [commit.sha for commit in commits] == commits_in(pull["rev_list"])
    allowlist = [Allowed.model_validate(entry) for entry in load("allowlist.json")["allowed"]]
    print("Every commit:")
    for line in gate(scan_commits(commits), allowlist) or ["No secrets found."]:
        print(" ", line)
    print("The last commit only:", gate(scan_commits(commits[-1:]), allowlist) or "no secrets found, wrongly.")
