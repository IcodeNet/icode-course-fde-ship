"""Step 1.5: the intake service's local stack, a Docker Compose file, checked as data before anyone runs it.

Everything here reads YAML text: no Docker, no network and no cloud account. Run it with `python main.py`.
"""

import re
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

HERE = Path(__file__).parent

# A setting whose name ends in one of these words holds a secret, as in Module 0.
SECRET_WORDS = frozenset({"KEY", "TOKEN", "SECRET", "PASSWORD"})

# A whole value that only refers to the shell: ${NAME}, ${NAME:?message}, ${NAME?message} or $NAME. A default
# (${NAME:-value} or ${NAME-value}) is not one of them: its value is written in the file.
REFERENCE = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*(?::?\?[^}]*)?\}|\$[A-Za-z_][A-Za-z0-9_]*")

# A URL with a password in it, scheme://user:password@host, whatever the setting is called (INTAKE_DATABASE_URL,
# say). Group 1 is the password. The user name and the password hold no `/`, `?` or `#`, which end the part of a URL
# before its path, query and fragment, so https://host.example?next=a:b@c holds no password. A value can hold more
# than one URL: look at every match (URL_PASSWORD.finditer), not only the first.
# A Compose interpolation such as ${DB_USER:?set} is one piece of a user name or a password: its `:` and `?` belong to
# it, not to the URL, so it is read whole before any delimiter. `$$` is Compose's way to write one `$`, so it is one
# piece too, and the `{` after it is an ordinary character. Any other `$`, as in $DB_USER, is an ordinary character.
# A URL with nothing between `:` and `@` (intake:@db) has an empty password: nothing is written, so it is not found.
PIECE = r"\$\$|\$\{[^}]*\}|\$(?!\{)"
URL_PASSWORD = re.compile(rf"://(?:{PIECE}|[^/?#@\s:$])*:((?:{PIECE}|[^/?#@\s$])+)@")

# The addresses that only this computer can reach: IPv4's and IPv6's loopback.
LOOPBACK = frozenset({"127.0.0.1", "::1"})


def load_compose(name: str) -> dict[str, Any]:
    """A Compose file beside this one, read as data."""
    compose: dict[str, Any] = yaml.safe_load((HERE / name).read_text(encoding="utf-8"))
    return compose


def published_host(port: str | int | dict[str, Any]) -> str | None:
    """The host address a published port is bound to, or None when it is bound to every address of the computer.

    The short form is "[HOST:]HOST_PORT:CONTAINER_PORT[/PROTOCOL]" or just "CONTAINER_PORT" (YAML may read that one
    as a number), and an IPv6 host is written in brackets: "[::1]:8000:8000". The long form is a mapping with
    `target`, `published` and, when it is bound to one address, `host_ip`. With no host, Compose publishes the port
    on every address, and with only a container port it also picks a host port at random.
    """
    raise NotImplementedError("Not implemented: published_host")


def port_problems(service: str, ports: list[str | int | dict[str, Any]]) -> list[str]:
    """One line per port of `service` that is not bound to a loopback address (LOOPBACK), in order:

    "<service>: port <port> is published on every network this computer is on; bind it to 127.0.0.1."
    when it has no host, and "<service>: port <port> is published on <host>; bind it to 127.0.0.1." when it is bound
    to another address. <port> is the short form as written, or "target <target>" for the long form.
    """
    raise NotImplementedError("Not implemented: port_problems")


def environment_problems(service: str, environment: dict[str, Any] | list[str]) -> list[str]:
    """One line per secret written into the file, in order:

    "<service>: <NAME> is written in the Compose file; use ${<NAME>} and keep the value out of the file."

    A secret is a setting whose value is written in the file and whose name ends in a word of SECRET_WORDS (its last
    part after `_`, in any case), or whose value holds a URL with a password (URL_PASSWORD, any of its URLs) that is
    not itself a reference, whatever the setting is called. The mapping form is NAME: value; the list form is
    "NAME=value", or "NAME" alone, which takes the value from the shell and writes none. A whole value that
    REFERENCE matches is filled in from the shell when Compose runs, and an empty or missing value (NAME: with
    nothing after it) writes nothing. Anything else is written, a default such as ${NAME:-hunter2} and a reference
    with text around it included.
    """
    raise NotImplementedError("Not implemented: environment_problems")


def has_healthcheck(service: dict[str, Any]) -> bool:
    """True when a service has a healthcheck that runs: present, not `disable: true`, and not a `test` of ["NONE"]."""
    check = service.get("healthcheck")
    if not isinstance(check, dict):
        return False
    return not check.get("disable") and check.get("test") not in (["NONE"], "NONE")


def compose_problems(compose: dict[str, Any]) -> list[str]:
    """Everything wrong with a Compose file, service by service in the file's order. Empty means none.

    For each service, in this order:
    1. Its image, when it names one, has no tag or the tag `latest` (the tag is after the last `:` of the last part
       after `/`): "<service>: image <image> is not pinned to a version."
    2. port_problems for its `ports`.
    3. environment_problems for its `environment`.
    4. For each service it depends on, in order:
       - service_completed_successfully, for a job that runs once and exits, such as a migration: fine as it is.
       - service_healthy, when the dependency has no working healthcheck (none, `disable: true`, or a `test` of
         ["NONE"]): "<dependency> has no healthcheck, so Compose cannot start <service>."
       - any other condition: "<service> waits for <dependency> with <condition>, not until it is ready: use
         condition: service_healthy."
       The list form (`depends_on: [db]`) and a mapping with no `condition` mean service_started, Compose's
       default.
    """
    raise NotImplementedError("Not implemented: compose_problems")


if __name__ == "__main__":
    for file in ("compose-pilot.yml", "compose.yml"):
        print(f"{file}:")
        for line in compose_problems(load_compose(file)) or ["No problems found."]:
            print(" ", line)
