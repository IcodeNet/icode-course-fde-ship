"""Step 7.3: the image and the pipeline. Modules 1 and 2 for the intake assistant: every stage of its image pinned by
digest and run as a numbered user, and a pipeline in which nothing deploys before the tests and the scan, only the
deploy jobs can ask for a cloud token, and every action is pinned.

Everything here reads files beside this one: two Dockerfiles and two workflows, read as text and with pyyaml. No
Docker, no GitHub and no network. Run it with `python main.py`.
"""

import re
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

HERE = Path(__file__).parent

# An image's exact digest, and an action's full commit SHA: 64 and 40 lower-case hex digits.
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")
COMMIT = re.compile(r"@[0-9a-f]{40}$")
# The jobs every deploy must wait for, directly or through others: the tests, and the image's scan.
BEFORE_DEPLOY = ("test", "scan")


def read(name: str) -> str:
    """A file beside this one, as text."""
    return (HERE / name).read_text(encoding="utf-8")


def read_workflow(text: str) -> dict[str, Any]:
    """A workflow read with pyyaml. YAML 1.1 reads the key `on` as True; it is put back under "on"."""
    workflow: dict[Any, Any] = yaml.safe_load(text) or {}
    if True in workflow:
        workflow["on"] = workflow.pop(True)
    return workflow


def image_problems(dockerfile: str) -> list[str]:
    """What the firm's IT team refuses in a Dockerfile, read a line at a time (no continued lines; comments and blank
    lines skipped; keywords in any case). In this order:
    - each FROM whose image does not end with @sha256: and 64 lower-case hex digits (DIGEST), in order: "FROM <image>
      is not pinned by digest." (the image is the word after FROM; a flag such as --platform comes before it)
    - no USER after the last FROM, or one whose user (before any ":<group>") is not a number other than 0: "The
      final stage does not run as a numbered user; add USER with a number other than 0." (root is 0, and a name
      such as `intake` cannot be checked by a platform that asks for a user that is not root)"""
    raise NotImplementedError("Not implemented: image_problems")


def upstream(jobs: dict[str, Any], job: str) -> set[str]:
    """Every job that `job` waits for, directly or through others (its `needs`, a name or a list). A loop of needs
    ends, and `job` itself is never in the answer."""
    raise NotImplementedError("Not implemented: upstream")


def can_ask_for_token(permissions: Any) -> bool:
    """True when a workflow's or a job's `permissions` give `id-token: write`: as a key, or as GitHub's shorthand
    `write-all`, which gives every permission write access. Missing, `read-all` or `{}` give no token."""
    if permissions == "write-all":
        return True
    return isinstance(permissions, dict) and permissions.get("id-token") == "write"


def pipeline_problems(workflow: dict[str, Any]) -> list[str]:
    """What is wrong with the pipeline. In this order:
    - `id-token: write` in the workflow's top-level permissions (`can_ask_for_token`): "Every job can ask for a cloud
      token; give id-token: write only to the deploy jobs."
    - then, for each job in order:
      - a deploy job (one with an `environment`) that does not wait for one of BEFORE_DEPLOY (upstream), for each in
        that order: "<job> can run before <test or scan>."
      - a job that is not a deploy job whose permissions give `id-token: write` (`can_ask_for_token`): "<job> can ask
        for a cloud token but does not deploy."
      - each step's `uses` that is not pinned by a full commit SHA (COMMIT; a local action, "./...", is fine):
        "<job> uses <action> without pinning it by commit."
    """
    raise NotImplementedError("Not implemented: pipeline_problems")


def demo() -> None:
    """The intake assistant's image and pipeline, and the pilot's."""
    for dockerfile, workflow in (("Dockerfile", "ci.yml"), ("Dockerfile-pilot", "ci-pilot.yml")):
        print(f"{dockerfile} and {workflow}:")
        found = image_problems(read(dockerfile)) + pipeline_problems(read_workflow(read(workflow)))
        for line in found or ["The IT team can accept the image, and nothing deploys before the tests and the scan."]:
            print(" ", line)


if __name__ == "__main__":
    demo()
