"""Step 1.1: the intake service's Dockerfile, written so the firm's IT team accepts it, and the built image checked.

Everything here makes and reads text: no Docker, no network and no cloud account. Run it with `python main.py`.
"""

import fnmatch
import json
import math
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator
from review import DIGEST, SECRET_WORDS, dockerfile_problems, excludes_env

HERE = Path(__file__).parent

# A URL with a password in it, scheme://user:password@host, as step 1.5 reads one: the user name and the password
# hold no `/`, `?` or `#`, which end the part of a URL before its path, query and fragment. An image's environment is
# filled in when the image is built, so a password found there is in the image, whatever the setting is called.
URL_PASSWORD = re.compile(r"://[^/?#@\s:]*:([^/?#@\s]+)@")

# What the .dockerignore keeps out of every image of the course, in this order. `.env.example` is let back in on
# purpose: it holds only placeholders, and the last line that matches a file decides.
IGNORED = (".env", ".env.*", "!.env.example", ".git", ".github", ".venv", "__pycache__", "tests")


class ImageSpec(BaseModel):
    """What the intake service's image is built from. Acme Law is an invented firm of solicitors."""

    # A registry with a port (registry.example:5000/python:3.12-slim) is refused here, to keep the pattern short;
    # step 0.1's is_pinned reads one correctly.
    base: str = Field(pattern=r"^[a-z0-9./-]+:[A-Za-z0-9._-]+$", description="the base image and its tag")
    digest: str = Field(pattern=rf"^{DIGEST.pattern}$", description="the base image's exact digest, sha256:...")
    uid: int = Field(ge=1000, le=65534, description="the user the service runs as: never 0, root")
    port: int = Field(ge=1024, le=65535, description="the port uvicorn listens on inside the container")
    app: str = Field(pattern=r"^[a-z_][a-z0-9_.]*:[a-z_][a-z0-9_]*$", description="the ASGI app, module:object")
    lock: str = "requirements.lock"

    @field_validator("base")
    @classmethod
    def _not_latest(cls, base: str) -> str:
        if base.rpartition(":")[2].lower() == "latest":
            raise ValueError("the tag latest moves; name the series, such as 3.12-slim")
        return base


INTAKE = ImageSpec(
    base="python:3.12-slim",
    digest="sha256:" + "4f" * 32,  # invented: a real digest is copied from the registry when the base is chosen
    uid=10001,
    port=8000,
    app="intake.app:app",
)


def render_dockerfile(spec: ImageSpec) -> str:
    """The Dockerfile for `spec`, exactly these lines, each ending in a newline.

    Two stages: `build` installs the packages from the lock file with their hashes checked into /app/packages; the
    final stage copies only those packages and the code, so the lock file, pip's cache and anything else the build
    needed stay behind. The base image ships its own pip, which the service never uses, so the final stage removes
    it. Both stages start from the base pinned by its digest (`<base>@<digest>`). The user is created before the
    files it runs, and the code is owned by root, so the service can read its code and not change it.

        FROM <base>@<digest> AS build
        WORKDIR /app
        COPY <lock> .
        RUN pip install --no-cache-dir --require-hashes --target /app/packages -r <lock>
        FROM <base>@<digest>
        RUN useradd --system --uid <uid> --no-create-home app
        RUN python -m pip uninstall --yes pip
        WORKDIR /app
        COPY --from=build /app/packages /app/packages
        COPY intake/ intake/
        ENV PYTHONPATH=/app/packages PYTHONUNBUFFERED=1
        USER <uid>
        EXPOSE <port>
        CMD ["python", "-m", "uvicorn", "<app>", "--host", "0.0.0.0", "--port", "<port>"]
    """
    pinned = f"{spec.base}@{spec.digest}"
    command = json.dumps(["python", "-m", "uvicorn", spec.app, "--host", "0.0.0.0", "--port", str(spec.port)])
    lines = [
        f"FROM {pinned} AS build",
        "WORKDIR /app",
        f"COPY {spec.lock} .",
        f"RUN pip install --no-cache-dir --require-hashes --target /app/packages -r {spec.lock}",
        f"FROM {pinned}",
        f"RUN useradd --system --uid {spec.uid} --no-create-home app",
        "RUN python -m pip uninstall --yes pip",
        "WORKDIR /app",
        "COPY --from=build /app/packages /app/packages",
        "COPY intake/ intake/",
        "ENV PYTHONPATH=/app/packages PYTHONUNBUFFERED=1",
        f"USER {spec.uid}",
        f"EXPOSE {spec.port}",
        f"CMD {command}",
    ]
    return "".join(line + "\n" for line in lines)


def render_dockerignore(extra: tuple[str, ...] = ()) -> str:
    """The .dockerignore: the lines of IGNORED in order, then each line of `extra` that is not already there, each
    ending in a newline. Each extra line is read without the spaces at either end, as Docker reads it, before any
    check, and a blank one is left out.

    An extra line can never let a .env file back in: a line that starts with `!` is left out when its pattern (after
    a leading `/` or `**/`) starts with `.env`, or matches `.env` or `.env.production` by fnmatch's rules (as `*`
    does). `!.env.example` is already in IGNORED.
    """
    lines = list(IGNORED)
    for raw in extra:
        line = raw.strip()
        pattern = line.removeprefix("!").removeprefix("/").removeprefix("**/")
        lets_env_in = line.startswith("!") and (
            pattern.startswith(".env")
            or any(fnmatch.fnmatchcase(name, pattern) for name in (".env", ".env.production"))
        )
        if line and line not in lines and not lets_env_in:
            lines.append(line)
    return "".join(line + "\n" for line in lines)


def image_problems(inspect: list[dict[str, Any]], spec: ImageSpec, budget_mb: int) -> list[str]:
    """What is wrong with a built image, read from `docker image inspect` (a list holding one image). Empty means none.

    In this order:

    1. "the image is <size> MB, over the budget of <budget_mb> MB." when `Size` (in bytes) is over the budget.
       A megabyte here is 1,000,000 bytes, as Docker counts, and the size is rounded up to the next whole MB, so an
       image over the budget is never shown at the budget.
    2. "the image runs as root: Config.User is <user or 'not set'>." when `Config.User` is empty, missing, `root` or
       `0` (with or without a group, such as `0:0`).
    3. "the image runs as <user>, not <spec.uid>." when it is another user.
    4. One line per setting in `Config.Env` (each `NAME=value`) whose name ends in a word of SECRET_WORDS (its last
       part after `_`, in any case), or whose value holds a URL with a password (URL_PASSWORD), such as
       INTAKE_DATABASE_URL=postgresql://intake:<password>@db/intake: "the image holds <NAME> in its environment." in
       the order of `Config.Env`.
    5. "the image does not expose <spec.port>/tcp." when `Config.ExposedPorts` lacks it.

    The lines never repeat a setting's value.
    """
    (image,) = inspect
    config = image.get("Config") or {}
    problems: list[str] = []
    size_mb = math.ceil(image["Size"] / 1_000_000)
    if image["Size"] > budget_mb * 1_000_000:
        problems.append(f"the image is {size_mb} MB, over the budget of {budget_mb} MB.")
    user = config.get("User") or ""
    if user.partition(":")[0] in {"", "root", "0"}:
        problems.append(f"the image runs as root: Config.User is {user or 'not set'}.")
    elif user.partition(":")[0] != str(spec.uid):
        problems.append(f"the image runs as {user}, not {spec.uid}.")
    for setting in config.get("Env") or []:
        name, _, value = setting.partition("=")
        if name.upper().split("_")[-1] in SECRET_WORDS or URL_PASSWORD.search(value):
            problems.append(f"the image holds {name} in its environment.")
    if f"{spec.port}/tcp" not in (config.get("ExposedPorts") or {}):
        problems.append(f"the image does not expose {spec.port}/tcp.")
    return problems


def load_inspect(name: str) -> list[dict[str, Any]]:
    """A recorded `docker image inspect` beside this file, without its `_about` note."""
    recorded: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    images: list[dict[str, Any]] = recorded["images"]
    return images


if __name__ == "__main__":
    dockerfile, dockerignore = render_dockerfile(INTAKE), render_dockerignore()
    print(dockerfile)
    print("Step 0.1's review of it:", dockerfile_problems(dockerfile, dockerignore) or "no problems")
    print(".dockerignore keeps .env out:", excludes_env(dockerignore))
    for name in ("image-pilot.json", "image-intake.json"):
        print(f"{name}:")
        for line in image_problems(load_inspect(name), INTAKE, budget_mb=250) or ["No problems found."]:
            print(" ", line)
