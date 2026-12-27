"""Step 0.1: would the law firm's IT team run the pilot's container image?

Everything here reads text: no Docker, no network and no cloud account. Run it with `python main.py`.
"""

import fnmatch
import json
import re
import shlex
from dataclasses import dataclass

# A setting whose name ends in one of these words holds a secret: ANTHROPIC_API_KEY, DB_PASSWORD, CLIENT_SECRET.
SECRET_WORDS = frozenset({"KEY", "TOKEN", "SECRET", "PASSWORD"})

# An image digest: the fingerprint of one exact image.
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")

# The flags at the start of an instruction's arguments, such as `--chown=app --chmod=644 `.
FLAGS = re.compile(r"^(?:--\S+\s+)+")

# The Dockerfile that the two-week pilot left behind. Acme Law is an invented firm of solicitors; its intake service
# is a FastAPI app, served by uvicorn, that reads enquiries from would-be clients.
PILOT_DOCKERFILE = """\
# The intake assistant, as the pilot ran it on a laptop.
FROM python:latest
WORKDIR /app
ARG PIP_INDEX_TOKEN
ENV MODEL_API_KEY=acme-pilot-not-a-real-key \\
    PORT=8000
COPY . .
RUN pip install -r requirements.txt
CMD ["uvicorn", "intake.app:app", "--host", "127.0.0.1", "--port", "8000"]
"""

# The pilot has no .dockerignore file at all.
PILOT_DOCKERIGNORE: str | None = None


@dataclass(frozen=True)
class Instruction:
    """One instruction of a Dockerfile: the line it starts on, its keyword in capitals, and the rest of it."""

    line: int
    keyword: str
    arguments: str


def instructions(text: str) -> list[Instruction]:
    """Every instruction in a Dockerfile, in order.

    - A line whose first non-space character is `#` is a comment, and a blank line is skipped.
    - A line that ends with a backslash continues on the next line: the backslash goes, and the parts are joined with
      one space. Comment lines and blank lines inside a continued instruction are skipped.
    - `line` is the number of the line the instruction starts on, counting from 1.
    - The keyword is the first word, written in capitals whatever its case in the file, and ends at the first space
      or tab; `arguments` is the rest, without the spaces at either end, or "" when there is none.
    """
    logical: list[tuple[int, list[str]]] = []
    continued = False
    for number, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not continued:
            logical.append((number, []))
        continued = stripped.endswith("\\")
        logical[-1][1].append(stripped.removesuffix("\\").strip())
    found: list[Instruction] = []
    for start, parts in logical:
        words = " ".join(part for part in parts if part).split(None, 1)
        if not words:
            continue
        keyword, *rest = words
        found.append(Instruction(start, keyword.upper(), rest[0] if rest else ""))
    return found


def _words(arguments: str) -> list[str]:
    """The words of an instruction's arguments, in the JSON form, `["uvicorn", "app:app"]`, or the shell form.

    The JSON form may follow flags such as `--chown=app`, which are left out of its words; in the shell form the flags
    are words like any other. Shell-form text with an unmatched quote is split at spaces.
    """
    rest = FLAGS.sub("", arguments)
    if rest.startswith("["):
        try:
            return [str(word) for word in json.loads(rest)]
        except json.JSONDecodeError:
            pass
    try:
        return shlex.split(arguments)
    except ValueError:  # an unmatched quote, as in `echo it's ready`
        return arguments.split()


def _runs_uvicorn(words: list[str]) -> bool:
    """True when the command runs uvicorn: a word `uvicorn`, or a path ending in `/uvicorn`."""
    return any(word == "uvicorn" or word.endswith("/uvicorn") for word in words)


def _hosts(words: list[str]) -> list[str]:
    """The hosts that `--host` names, as `--host 127.0.0.1` or `--host=127.0.0.1`, in the order they are written."""
    hosts: list[str] = []
    for index, option in enumerate(words):
        if option == "--host" and index + 1 < len(words):
            hosts.append(words[index + 1])
        elif option.startswith("--host="):
            hosts.append(option.removeprefix("--host="))
    return hosts


def _is_secret_name(name: str) -> bool:
    """True when a setting's name says it holds a secret: its last part after `_` is in SECRET_WORDS, in any case."""
    return name.upper().split("_")[-1] in SECRET_WORDS


def _setting_names(instruction: Instruction) -> list[str]:
    """The names an ENV or ARG sets.

    `ENV A=1 B=2` sets A and B; `ENV NAME value` (the old form) and `ARG NAME` set NAME.
    """
    words = _words(instruction.arguments)
    if not words:
        return []
    if "=" not in words[0]:
        return [words[0]]
    return [word.partition("=")[0] for word in words]


def is_pinned(image: str) -> bool:
    """True when an image reference names a version: a tag other than `latest`, or a digest.

    A digest is `sha256:` and 64 lower-case hexadecimal characters, after `@`. The tag is the part after the last `:`
    of the last path part, so a registry's port, as in `registry.example:5000/python`, is not a tag; an empty tag
    (`python:`) is none, and `latest` is refused in any case (`Latest`).
    """
    name, _, digest = image.partition("@")
    _, colon, tag = name.split("/")[-1].rpartition(":")
    return DIGEST.fullmatch(digest) is not None or (colon == ":" and tag != "" and tag.lower() != "latest")


def excludes_env(dockerignore: str | None) -> bool:
    """True when a .dockerignore file keeps `.env` out of the image. None means there is no .dockerignore.

    Each line is one pattern, without the spaces at either end; a blank line or a comment (a line starting with `#`)
    never matches. A pattern is matched against `.env` after a leading `!`, then `/`, then `**/` is taken off, with
    fnmatch's rules (`*` matches any run of characters). The last pattern that matches decides, as Docker does: a
    pattern that starts with `!` keeps the file in.
    """
    if dockerignore is None:
        return False
    excluded = False
    for raw in dockerignore.splitlines():
        pattern = raw.strip()
        keep = pattern.startswith("!")
        pattern = pattern.removeprefix("!").removeprefix("/").removeprefix("**/")
        if fnmatch.fnmatchcase(".env", pattern):
            excluded = not keep
    return excluded


def dockerfile_problems(text: str, dockerignore: str | None) -> list[str]:
    """One line per problem that stops the image from running in the customer's environment. Empty means none.

    `dockerignore` is the text of the .dockerignore file next to the Dockerfile, or None when there is none.
    The lines come in the order of the instructions they are about, and within one instruction in this order:

    1. A FROM whose image has no version: no tag, or the tag `latest`, and no `@sha256:` digest.
       "line <n>: the base image <image> is not pinned to a version."
       A FROM that names an earlier stage (`FROM base`, after `FROM python:3.12-slim AS base`, in any case) and
       `FROM scratch` (the empty image) are fine. Flags such as `--platform=linux/amd64` are not the image.
    2. An ENV or ARG that sets a name ending in KEY, TOKEN, SECRET or PASSWORD (its last part after `_`, in any
       case), one line per name, in the order they are written:
       ENV: "line <n>: <NAME> is set in the image, where anyone who pulls it can read it."
       ARG: "line <n>: <NAME> is a build argument, which the image's history keeps; pass it as a build secret."
       ENV takes `NAME=value` pairs, several on one line, or the old form `ENV NAME value`, which sets one name.
    3. A COPY or ADD of the whole folder (a source of `.` or `./`) when .dockerignore does not exclude `.env`:
       "line <n>: COPY . puts the .env file into the image; add .env to .dockerignore."
       (with ADD in place of COPY for an ADD), in the JSON form or the shell form. The last word is the
       destination; every word before it is a source. excludes_env reads .dockerignore.
    4. A CMD or ENTRYPOINT whose last `--host` (the one uvicorn uses) is `127.0.0.1` or `localhost`, written as
       `--host 127.0.0.1` or `--host=localhost`, in the JSON form `["uvicorn", ...]` or the shell form:
       "line <n>: the service listens on <host>, so nothing outside the container can reach it."
       Or one that runs uvicorn (a word `uvicorn`, or a path ending in `/uvicorn`) and names no host, so uvicorn
       uses its default, 127.0.0.1:
       "line <n>: uvicorn listens on 127.0.0.1 unless --host says otherwise, so nothing outside the container can
       reach it." (one line). Each instruction is read on its own.

    Then, last, about the image as a whole:

    5. The final stage (the instructions after the last FROM) may run as root: its user is root (`root` or `0`, with
       or without a group, such as `0:0`) or this Dockerfile never sets one. A stage starts with the user of the stage
       it is built from (`FROM base` after `FROM python:3.12-slim AS base` and `USER 1000` starts as user 1000). A
       stage built from an image starts with that image's own user, which this check cannot see (most images run as
       root; some, such as distroless `:nonroot`, do not), so it counts as no user until a USER says so.
       "the service may run as root: add a USER that is not root to the final stage."
    """
    problems: list[str] = []
    stage_users: dict[str, str | None] = {}
    stage: str | None = None
    user: str | None = None
    for instruction in instructions(text):
        if instruction.keyword in {"FROM", "COPY", "ADD", "CMD", "ENTRYPOINT"}:
            words = _words(instruction.arguments)
        if instruction.keyword == "FROM":
            if stage is not None:
                stage_users[stage] = user
            names = [word for word in words if not word.startswith("--")]
            image = names[0]
            known = image.lower() in stage_users
            if not known and image != "scratch" and not is_pinned(image):
                problems.append(f"line {instruction.line}: the base image {image} is not pinned to a version.")
            user = stage_users[image.lower()] if known else None
            stage = names[2].lower() if len(names) == 3 else None
        elif instruction.keyword == "ENV":
            problems += [
                f"line {instruction.line}: {name} is set in the image, where anyone who pulls it can read it."
                for name in _setting_names(instruction)
                if _is_secret_name(name)
            ]
        elif instruction.keyword == "ARG":
            problems += [
                f"line {instruction.line}: {name} is a build argument, which the image's history keeps; "
                "pass it as a build secret."
                for name in _setting_names(instruction)
                if _is_secret_name(name)
            ]
        elif instruction.keyword in {"COPY", "ADD"}:
            sources = words[:-1]
            if any(source in {".", "./"} for source in sources) and not excludes_env(dockerignore):
                problems.append(
                    f"line {instruction.line}: {instruction.keyword} . puts the .env file into the image; "
                    "add .env to .dockerignore."
                )
        elif instruction.keyword in {"CMD", "ENTRYPOINT"}:
            hosts = _hosts(words)
            for host in hosts[-1:]:
                if host in {"127.0.0.1", "localhost"}:
                    problems.append(
                        f"line {instruction.line}: the service listens on {host}, "
                        "so nothing outside the container can reach it."
                    )
            if not hosts and _runs_uvicorn(words):
                problems.append(
                    f"line {instruction.line}: uvicorn listens on 127.0.0.1 unless --host says otherwise, "
                    "so nothing outside the container can reach it."
                )
        elif instruction.keyword == "USER":
            user = instruction.arguments.partition(":")[0]
    if user is None or user in {"root", "0"}:
        problems.append("the service may run as root: add a USER that is not root to the final stage.")
    return problems


if __name__ == "__main__":
    print("The pilot's Dockerfile, as the firm's IT team reads it:")
    for problem in dockerfile_problems(PILOT_DOCKERFILE, PILOT_DOCKERIGNORE) or ["No problems found."]:
        print(" ", problem)
