"""Step 0.2: which secrets has the pilot already shared, and what must the firm change?

Everything here reads text from pilot.json: no git, no network and no cloud account. Run it with `python main.py`.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).parent

# A setting whose name ends in one of these words holds a secret, as in step 0.1.
SECRET_WORDS = frozenset({"KEY", "TOKEN", "SECRET", "PASSWORD"})

# An AWS access key ID: AKIA (a long-lived key) or ASIA (a temporary one), then 16 capital letters or digits. The ID is
# the public half of a key, not the secret itself, but it shows that a key exists and where it was shared.
AWS_KEY_ID = re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")

# A URL with a password before the host, as in scheme://user:password@host, or scheme://:password@host with no user
# name. Group 1 is the password. Neither part may hold `?` or `#`, where a URL's query and fragment start, so
# `https://host?next=a:b@c` holds no password.
URL_PASSWORD = re.compile(r"[a-z][a-z0-9+.-]*://[^\s/:@?#]*:([^\s/@?#]+)@")

# A setting on one line, in the forms .env files, YAML, Compose and Python use: NAME=value, export NAME=value,
# NAME: value, - NAME=value (a Compose list), NAME = value, "NAME": value, and a typed Python field such as
# name: str = value. Group 1 is the name and group 2 everything after the = or the :.
SETTING = re.compile(
    r"""^\s*(?:-\s+)?(?:export\s+)?["']?([A-Za-z_][A-Za-z0-9_]*)["']?"""
    r"""\s*(?::\s*[A-Za-z_][\w.\[\], |]*?\s*=|[:=])\s*(.*)$"""
)

# An inline comment at the end of a value: a space, then `#` and the rest of the line.
COMMENT = re.compile(r"\s+#.*$")

# The names of files that list settings with placeholders, and belong in a repository: never a committed .env file.
EXAMPLE_FILES = frozenset({".env.example", ".env.sample", ".env.template"})

# A value in one pair of matching quotes, "..." or '...'. Group 2 is the text inside them.
QUOTED = re.compile(r"""(["'])(.*)\1""", re.DOTALL)

# What every finding but a committed .env file tells the firm to do.
FIX = "change it at the service that issued it, then remove it from the file."

# What each kind of finding is, for the review. A finding never holds the secret itself.
RULES = {
    "env-file": "a .env file is committed",
    "aws-key-id": "an AWS access key ID",
    "url-password": "a password inside a URL",
    "secret-setting": "a value for {name}",
}


@dataclass(frozen=True)
class Finding:
    """A secret in a file: its path, its line (0 for the file as a whole), its rule, and a setting's name if any."""

    path: str
    line: int
    rule: str
    name: str = ""


def load_pilot() -> dict[str, str]:
    """The pilot repository's files, path to text."""
    files: dict[str, str] = json.loads((HERE / "pilot.json").read_text(encoding="utf-8"))["files"]
    return files


def unquoted(value: str) -> str | None:
    """The text inside one pair of matching quotes around the whole value, or None when it is not quoted."""
    match = QUOTED.fullmatch(value)
    return None if match is None else match.group(2)


def is_placeholder(value: str) -> bool:
    """True when a value stands in for a secret instead of being one.

    The value is read without the spaces at either end, then without one pair of matching quotes around it ("..." or
    '...') and the spaces inside them. It is a placeholder when what is left is empty, is written in angle brackets
    (`<your key>`), or is a reference to a value kept somewhere else, which starts with `${` (`${MODEL_API_KEY}` in
    Compose, `${{ secrets.MODEL_API_KEY }}` in GitHub Actions).
    """
    text = value.strip()
    inside = unquoted(text)
    if inside is not None:
        text = inside.strip()
    return not text or (text.startswith("<") and text.endswith(">")) or text.startswith("${")


def find_secrets(path: str, text: str) -> list[Finding]:
    """Every secret in one file, in order.

    First, for the file as a whole (line 0): rule "env-file" when the file's own name (the last part of `path`) is
    `.env` or starts with `.env.`, except the names in EXAMPLE_FILES, which hold placeholders and belong in the
    repository.

    Then line by line, counting from 1, and on each line in this order:

    1. "aws-key-id": the line holds an AWS access key ID (AWS_KEY_ID), once per line.
    2. "url-password": the line holds a URL with a password (URL_PASSWORD) that is not a placeholder, once per line.
    3. "secret-setting", with `name`: the line is a setting (SETTING) whose name ends in a word of SECRET_WORDS (its
       last part after `_`, in any case) and whose value is a literal secret. The value is what SETTING's group 2
       holds, without an inline comment (COMMENT), then without the spaces at either end, then without a `,` at its
       end, then without spaces again. It is a literal when it is a quoted string ("..." or '...'), or, outside a
       Python file (a path ending in `.py`), a single word with no space, `(`, `)`, `[` or `]` in it; and it is not a
       placeholder. So `os.environ["MODEL_API_KEY"]` and, in Python, `settings.api_key` are code that reads a
       secret, not a secret.
    """
    findings: list[Finding] = []
    name = path.split("/")[-1]
    if name == ".env" or (name.startswith(".env.") and name not in EXAMPLE_FILES):
        findings.append(Finding(path, 0, "env-file"))
    for number, line in enumerate(text.splitlines(), start=1):
        if AWS_KEY_ID.search(line):
            findings.append(Finding(path, number, "aws-key-id"))
        if any(not is_placeholder(password) for password in URL_PASSWORD.findall(line)):
            findings.append(Finding(path, number, "url-password"))
        setting = SETTING.match(line)
        if setting is None or setting.group(1).upper().split("_")[-1] not in SECRET_WORDS:
            continue
        value = COMMENT.sub("", setting.group(2)).strip().removesuffix(",").strip()
        quoted = unquoted(value) is not None
        word = not path.endswith(".py") and not any(character in value for character in " ()[]")
        if (quoted or word) and not is_placeholder(value):
            findings.append(Finding(path, number, "secret-setting", setting.group(1)))
    return findings


def review(files: dict[str, str]) -> list[str]:
    """The review for the firm: one line per finding in every file, by path in alphabetical order, then in the order
    find_secrets gives them. A clean repository gives an empty list.

    - "env-file": "<path>: a .env file is committed; change every value in it at the service that issued it, then
      delete the file and add .env to .gitignore." Changing comes first: deleting the file does not take the values
      back, so they must stop working before anything else.
    - any other rule: "<path>:<line>: <what the rule finds>; change it at the service that issued it, then remove
      it from the file." What the rule finds is its text in RULES, with the setting's name in place of {name}.

    A line never repeats the secret it is about.
    """
    lines: list[str] = []
    for path in sorted(files):
        for finding in find_secrets(path, files[path]):
            if finding.rule == "env-file":
                lines.append(
                    f"{path}: a .env file is committed; change every value in it at the service that issued it, "
                    "then delete the file and add .env to .gitignore."
                )
            else:
                what = RULES[finding.rule].format(name=finding.name)
                lines.append(f"{path}:{finding.line}: {what}; {FIX}")
    return lines


if __name__ == "__main__":
    print("The pilot repository, as the firm's security team reads it:")
    for line in review(load_pilot()) or ["No secrets found."]:
        print(" ", line)
