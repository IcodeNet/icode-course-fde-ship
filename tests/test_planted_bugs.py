"""Each lesson's tests catch the mistakes a learner is likely to make.

Every case copies a step's solution, plants one bug in its main.py, runs the step's own tests on the copy and expects
them to fail on a check of their own. A planted bug that the tests do not catch is a gap in the specification.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

EXERCISES = Path(__file__).resolve().parents[1] / "course" / "exercises"
# A line of pytest's report for a test that failed on its own check (an assert, pytest.fail or pytest.raises), not
# on an exception from the code: "E   assert ...", "E   AssertionError: ..." or "E   Failed: ...".
CAUGHT = re.compile(r"^E\s+(assert\b|AssertionError\b|Failed:)", re.MULTILINE)

# (step, what the bug is, text in the solution's main.py, the text that replaces it)
PLANTED = [
    (
        "01",
        "line numbers count from 0",
        "enumerate(text.splitlines(), start=1)",
        "enumerate(text.splitlines(), start=0)",
    ),
    (
        "01",
        "a comment inside a continued instruction is kept",
        'if not stripped or stripped.startswith("#"):',
        "if not stripped:",
    ),
    ("01", "every line is its own instruction", "        if not continued:\n", "        if True:\n"),
    ("01", "the keyword keeps its case", "Instruction(start, keyword.upper(), ", "Instruction(start, keyword, "),
    ("01", "only a space ends the keyword, not a tab", ".split(None, 1)", '.split(" ", 1)'),
    ("01", "a registry's port is read as a tag", 'name.split("/")[-1].rpartition(":")', 'name.rpartition(":")'),
    ("01", "an earlier stage is reported as an unpinned image", "if not known and ", "if "),
    (
        "01",
        "a stage is looked up in the case it is written",
        "known = image.lower() in stage_users",
        "known = image in stage_users",
    ),
    ("01", "scratch is reported as an unpinned image", ' and image != "scratch"', ""),
    (
        "01",
        "a flag such as --platform is read as the image",
        'names = [word for word in words if not word.startswith("--")]',
        "names = words",
    ),
    (
        "01",
        "a secret build argument is not reported",
        'elif instruction.keyword == "ARG":',
        'elif instruction.keyword == "ARGS":',
    ),
    ("01", "COPY . is reported even when .dockerignore keeps .env out", " and not excludes_env(dockerignore)", ""),
    (
        "01",
        "ADD of the whole folder is missed",
        'instruction.keyword in {"COPY", "ADD"}',
        'instruction.keyword == "COPY"',
    ),
    ("01", "a source of ./ is missed", 'source in {".", "./"}', 'source == "."'),
    ("01", "the destination is read as a source", "sources = words[:-1]", "sources = words"),
    ("01", "the first matching .dockerignore line decides", "excluded = not keep", "excluded = excluded or not keep"),
    ("01", "a line starting with ! is read as an exclusion", 'keep = pattern.startswith("!")', "keep = False"),
    ("01", "a leading / is kept on a pattern", '.removeprefix("!").removeprefix("/")', '.removeprefix("!")'),
    ("01", "a service on localhost is missed", 'if host in {"127.0.0.1", "localhost"}:', 'if host == "127.0.0.1":'),
    (
        "01",
        "an earlier stage's USER counts for a stage built from an image",
        "user = stage_users[image.lower()] if known else None",
        "user = stage_users[image.lower()] if known else user",
    ),
    (
        "01",
        "a stage built from an earlier stage starts as root",
        "user = stage_users[image.lower()] if known else None",
        "user = None",
    ),
    (
        "01",
        "a stage's user is never recorded",
        "                stage_users[stage] = user\n",
        "                stage_users[stage] = None\n",
    ),
    (
        "01",
        "the first USER decides",
        'user = instruction.arguments.partition(":")[0]',
        'user = user or instruction.arguments.partition(":")[0]',
    ),
    (
        "01",
        "root with a group is not read as root",
        'user = instruction.arguments.partition(":")[0]',
        "user = instruction.arguments",
    ),
    ("01", "user 0 is not read as root", 'user in {"root", "0"}', 'user == "root"'),
    ("02", "$NAME is read as a reference", 'text.startswith("${")', 'text.startswith("$")'),
    ("02", "a reference is read as a secret", ' or text.startswith("${")', ""),
    (
        "02",
        "an opening angle bracket alone is a placeholder",
        '(text.startswith("<") and text.endswith(">"))',
        'text.startswith("<")',
    ),
    ("02", "quotes are not taken off a value", "    if inside is not None:\n        text = inside.strip()\n", ""),
    ("02", "spaces inside the quotes are kept", "text = inside.strip()", "text = inside"),
    ("02", "the whole path is compared, not the file's name", 'name = path.split("/")[-1]', "name = path"),
    (
        "02",
        "a placeholder password in a URL is reported",
        "any(not is_placeholder(password) for password in URL_PASSWORD.findall(line))",
        "URL_PASSWORD.search(line)",
    ),
    (
        "02",
        "only the first password on a line is checked",
        "any(not is_placeholder(password) for password in URL_PASSWORD.findall(line))",
        'not is_placeholder((URL_PASSWORD.findall(line) or ["<none>"])[0])',
    ),
    (
        "02",
        "a secret word anywhere in a name counts",
        'setting.group(1).upper().split("_")[-1] not in SECRET_WORDS',
        "not any(word in setting.group(1).upper() for word in SECRET_WORDS)",
    ),
    ("02", "a lower-case name is missed", 'setting.group(1).upper().split("_")', 'setting.group(1).split("_")'),
    ("02", "a trailing comma is read as part of the value", '.strip().removesuffix(",").strip()', ".strip()"),
    (
        "02",
        "code that reads a secret is reported",
        "if (quoted or word) and not is_placeholder(value):",
        "if not is_placeholder(value):",
    ),
    ("02", "a quoted value with spaces is missed", "if (quoted or word) and not", "if word and not"),
    ("02", "files are reviewed in the order given", "for path in sorted(files):", "for path in files:"),
    (
        "02",
        "the .env finding says to delete the file before changing its values",
        'f"{path}: a .env file is committed; change every value in it at the service that issued it, "\n                    "then delete the file and add .env to .gitignore."',
        'f"{path}: a .env file is committed; delete it, add .env to .gitignore and change every value in it."',
    ),
    (
        "02",
        "the review repeats the line it is about",
        "what = RULES[finding.rule].format(name=finding.name)",
        "what = files[path].splitlines()[finding.line - 1]",
    ),
    ("02", "the setting's name is left out", ".format(name=finding.name)", '.format(name="a setting")'),
    ("01", "uvicorn with no --host is not reported", "if not hosts and _runs_uvicorn(words):", "if False:"),
    (
        "01",
        "uvicorn's default host is reported even when --host names one",
        "if not hosts and _runs_uvicorn(words):",
        "if _runs_uvicorn(words):",
    ),
    ("01", "an empty tag pins an image", ' and tag != ""', ""),
    ("01", "any text after @ counts as a digest", "DIGEST.fullmatch(digest) is not None", "bool(digest)"),
    ("01", "latest in capitals counts as a version", 'tag.lower() != "latest"', 'tag != "latest"'),
    (
        "02",
        ".env.sample and .env.template are reported as committed .env files",
        "name not in EXAMPLE_FILES",
        'name != ".env.example"',
    ),
    ("02", "an inline comment is read as part of the value", 'COMMENT.sub("", setting.group(2))', "setting.group(2)"),
    (
        "02",
        "an unquoted word in Python is read as a literal",
        'word = not path.endswith(".py") and not any(',
        "word = not any(",
    ),
    (
        "01",
        "the tag latest counts as a version",
        '(colon == ":" and tag != "" and tag.lower() != "latest")',
        '(colon == ":" and tag != "")',
    ),
    ("01", "a digest does not pin an image", "return DIGEST.fullmatch(digest) is not None or ", "return "),
    ("01", "the first --host decides", "for host in hosts[-1:]:", "for host in hosts[:1]:"),
    ("02", ".env.example is reported as a committed .env file", " and name not in EXAMPLE_FILES", ""),
    ("02", ".env.production is missed", ' or (name.startswith(".env.") and name not in EXAMPLE_FILES)', ""),
    (
        "02",
        "spaces after a trailing comma keep the comma",
        'setting.group(2)).strip().removesuffix(",").strip()',
        'setting.group(2)).removesuffix(",").strip()',
    ),
]


@pytest.mark.parametrize(("step", "bug", "old", "new"), PLANTED, ids=[f"{step}: {bug}" for step, bug, _, _ in PLANTED])
def test_the_steps_tests_catch_the_planted_bug(step, bug, old, new, tmp_path):
    copy = tmp_path / step
    shutil.copytree(EXERCISES / step / "solution", copy, ignore=shutil.ignore_patterns("__pycache__", ".*"))
    source = (copy / "main.py").read_text(encoding="utf-8")
    assert source.count(old) == 1, f"the text to replace is not in the solution once: {old!r}"
    (copy / "main.py").write_text(source.replace(old, new), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short"],
        cwd=copy,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 1, f"{step}: the tests pass with the bug '{bug}':\n{result.stdout[-2000:]}"
    # Caught means a test's own check failed. A test that only crashes on the bug proves nothing about the
    # specification.
    assert CAUGHT.search(result.stdout), f"{step}: the bug '{bug}' only crashes the tests:\n{result.stdout[-2000:]}"
