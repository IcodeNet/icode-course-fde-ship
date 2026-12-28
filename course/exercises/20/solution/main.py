"""Step 2.1: the intake service's pipeline, a GitHub Actions workflow, checked as data before it runs.

Everything here reads YAML text: no GitHub, no runner and no network. Run it with `python main.py`.
"""

import re
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

HERE = Path(__file__).parent

# A full commit SHA: the 40 hexadecimal characters that name one commit, and only that commit, for ever.
FULL_SHA = re.compile(r"[0-9a-f]{40}")
# A container image's digest: sha256: and 64 hexadecimal characters, a hash of the image's contents (step 1.1).
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")

# The write permissions a job may hold, and the actions that need each one. A job that holds `write` on one of these
# must have a step that uses one of its actions; any other write permission is never needed by this pipeline.
# id-token: write lets a job ask GitHub for its OIDC token, which step 2.2 trades for a cloud role.
WRITE_NEEDS: dict[str, frozenset[str]] = {
    "id-token": frozenset({"aws-actions/configure-aws-credentials", "azure/login"}),
    "packages": frozenset({"docker/build-push-action"}),
    "security-events": frozenset({"github/codeql-action/upload-sarif"}),
}

# The firm's order of jobs: (job, the job it must wait for, directly or through others).
ORDER = (("build", "test"), ("scan", "build"))

# Text in a checkout's `ref` or `repository`, or in a `run` command, that names the pull request's own code, not the
# base repository's: its head (sha, ref or the fork's repository), its branch, or the merge commit GitHub makes of it
# with the base. Its number alone is not here: `gh pr comment ${{ github.event.number }}` brings in no code, and a
# ref built from the number is matched by PR_FETCH.
PR_CODE = (
    "github.event.pull_request.head.",
    "github.head_ref",
    "github.event.pull_request.merge_commit_sha",
)
# A command or a ref that fetches the pull request's own code: `gh pr checkout`, or GitHub's pull request refs,
# pull/<number>/head and pull/<number>/merge (with or without refs/ before them), the number written as digits or as
# an expression.
PR_FETCH = re.compile(r"gh pr checkout|\bpull/(?:\d|\$\{\{)")
# What joins two shell commands in one `run`: &&, ||, ;, a pipe, or a new line.
JOINS = re.compile(r"&&|\|\|?|;|\n")


def load_workflow(name: str) -> dict[str, Any]:
    """A workflow file beside this one, read as data.

    PyYAML follows YAML 1.1, which reads the words on, off, yes and no as true or false, so the key `on:` comes back
    as the boolean True. GitHub reads it as the text "on", and so does this function: it puts the triggers back under
    "on".
    """
    workflow: dict[Any, Any] = yaml.safe_load((HERE / name).read_text(encoding="utf-8"))
    if True in workflow:
        workflow["on"] = workflow.pop(True)
    return workflow


def triggers(workflow: dict[str, Any]) -> set[str]:
    """The events that start a workflow: `on` is one event, a list of events, or a mapping of event to settings."""
    on = workflow.get("on") or {}
    if isinstance(on, str):
        return {on}
    return {str(event) for event in on}


def needs(job: dict[str, Any]) -> list[str]:
    """The jobs a job waits for directly: `needs` is one job's id or a list of them."""
    value = job.get("needs") or []
    return [value] if isinstance(value, str) else [str(item) for item in value]


def action(uses: str) -> str:
    """The action a `uses` names, without its ref, in lower case: "Azure/login@v3" gives "azure/login".

    GitHub does not count case in an owner's or a repository's name, so neither does this course.
    """
    return (uses.rpartition("@")[0] if "@" in uses else uses).lower()


def upstream(workflow: dict[str, Any], job: str) -> set[str]:
    """Every job that `job` waits for, directly or through the jobs it waits for. A job never waits for itself.

    A job named in `needs` that the workflow does not have is still in the set. A loop of needs (GitHub refuses such
    a workflow) ends instead of running for ever.
    """
    jobs: dict[str, Any] = workflow.get("jobs") or {}
    found: set[str] = set()
    waiting = needs(jobs.get(job) or {})
    while waiting:
        name = waiting.pop()
        if name in found or name == job:
            continue
        found.add(name)
        waiting.extend(needs(jobs.get(name) or {}))
    return found


def pin_problems(workflow: dict[str, Any]) -> list[str]:
    """One line per action or reusable workflow that is not pinned, job by job in the file's order, then step by step.

    A step's `uses`, and a job's own `uses` (a reusable workflow), are pinned when:
    - they start with "./": an action or workflow in this repository, reviewed with it;
    - they start with "docker://" and have an "@" with a DIGEST after the last one; otherwise
      "<job>: <uses> is not pinned to a digest.";
    - for anything else, they have an "@" with a FULL_SHA (lower-case, as git writes it) after the last one; otherwise
      "<job>: <uses> is not pinned to a full commit SHA; a tag or a branch can be moved to other code."
    """
    problems: list[str] = []
    for name, job in (workflow.get("jobs") or {}).items():
        used = [job["uses"]] if "uses" in job else []
        used += [step["uses"] for step in job.get("steps") or [] if "uses" in step]
        for uses in map(str, used):
            _, at, ref = uses.rpartition("@")
            if uses.startswith("./"):
                continue
            if uses.startswith("docker://"):
                if not DIGEST.fullmatch(ref):
                    problems.append(f"{name}: {uses} is not pinned to a digest.")
                continue
            if not at or not FULL_SHA.fullmatch(ref):
                problems.append(
                    f"{name}: {uses} is not pinned to a full commit SHA; a tag or a branch can be moved to other code."
                )
    return problems


def permission_problems(workflow: dict[str, Any]) -> list[str]:
    """What the workflow's token may do beyond what its jobs need. Empty means least privilege.

    The workflow's own `permissions` (the default for every job) comes first:
    - missing: "The workflow sets no permissions, so its token gets the repository's default; set permissions:
      contents: read at the top."
    - "write-all": "The workflow grants write-all to every job; set permissions: contents: read at the top."
    - a mapping: one line per permission set to write, in the file's order: "The workflow grants <name>: write to
      every job; grant it only to the job that needs it."
    "read-all", {} and a mapping with only read and none are fine.

    Then each job's own `permissions`, job by job:
    - "write-all": "<job>: write-all gives this job every permission; name only what it needs."
    - a mapping: one line per permission set to write that no step of the job needs, as WRITE_NEEDS says (a step
      needs it when it uses one of its actions, whatever the ref): "<job>: <name>: write is not needed by any step of
      this job."
    """
    problems: list[str] = []
    top = workflow.get("permissions")
    if top is None:
        problems.append(
            "The workflow sets no permissions, so its token gets the repository's default; "
            "set permissions: contents: read at the top."
        )
    elif top == "write-all":
        problems.append("The workflow grants write-all to every job; set permissions: contents: read at the top.")
    elif isinstance(top, dict):
        for permission, level in top.items():
            if level == "write":
                problems.append(
                    f"The workflow grants {permission}: write to every job; grant it only to the job that needs it."
                )
    for name, job in (workflow.get("jobs") or {}).items():
        own = job.get("permissions")
        if own == "write-all":
            problems.append(f"{name}: write-all gives this job every permission; name only what it needs.")
        elif isinstance(own, dict):
            used = {action(str(step["uses"])) for step in job.get("steps") or [] if "uses" in step}
            for permission, level in own.items():
                if level == "write" and not used & WRITE_NEEDS.get(permission, frozenset()):
                    problems.append(f"{name}: {permission}: write is not needed by any step of this job.")
    return problems


def fetches_pr_code(step: dict[str, Any]) -> bool:
    """True when a step brings the pull request's own code onto the runner: actions/checkout with a `ref` or a
    `repository` that names it (PR_CODE) or one of its refs (PR_FETCH), or a `run` command that names it (PR_CODE:
    a fetch, a checkout or a clone of its head, branch or fork) or fetches it (PR_FETCH)."""
    if "uses" in step and action(str(step["uses"])) == "actions/checkout":
        settings = step.get("with") or {}
        where = f"{settings.get('ref', '')} {settings.get('repository', '')}"
    else:
        where = str(step.get("run", ""))
    return any(marker in where for marker in PR_CODE) or PR_FETCH.search(where) is not None


def runs_more(step: dict[str, Any]) -> bool:
    """True when a `run` step holds more than one command (JOINS between two that are not empty), so it can fetch
    the code and run it in the same step: `gh pr checkout 7 && python main.py`."""
    commands = [part for part in JOINS.split(str(step.get("run", ""))) if part.strip()]
    return len(commands) > 1


def pull_request_target_problems(workflow: dict[str, Any]) -> list[str]:
    """When `pull_request_target` starts the workflow, one line per job that brings the pull request's own code onto
    the runner (fetches_pr_code) and then may run it, in the file's order: a step comes after the first one that
    brings it in, or a step that brings it in also runs more commands itself (runs_more), wherever it is.

    "<job>: on pull_request_target, checks out the pull request's own code and then runs more steps, with the base
    repository's secrets and token; use pull_request, or treat the code as data only."

    Any step after it counts, because an action can run the code it finds (a setup action installs packages, for
    example). A workflow without `pull_request_target` has none of these problems.
    """
    if "pull_request_target" not in triggers(workflow):
        return []
    problems: list[str] = []
    for name, job in (workflow.get("jobs") or {}).items():
        steps = job.get("steps") or []
        fetched = [index for index, step in enumerate(steps) if fetches_pr_code(step)]
        if fetched and (fetched[0] < len(steps) - 1 or any(runs_more(steps[index]) for index in fetched)):
            problems.append(
                f"{name}: on pull_request_target, checks out the pull request's own code and then runs more steps, "
                "with the base repository's secrets and token; use pull_request, or treat the code as data only."
            )
    return problems


def order_problems(workflow: dict[str, Any]) -> list[str]:
    """The firm's order of jobs (ORDER), pair by pair: test, then build, then scan.

    For each (job, earlier) pair, in order: "The workflow has no <name> job." for each of the two that is missing
    (the job first, then the earlier one), and otherwise, when `earlier` is not upstream of `job`, "<job> does not
    wait for <earlier>: add it to needs."
    """
    jobs = workflow.get("jobs") or {}
    problems: list[str] = []
    for later, earlier in ORDER:
        missing = [name for name in (later, earlier) if name not in jobs]
        problems += [f"The workflow has no {name} job." for name in missing]
        if not missing and earlier not in upstream(workflow, later):
            problems.append(f"{later} does not wait for {earlier}: add it to needs.")
    return problems


def workflow_problems(workflow: dict[str, Any]) -> list[str]:
    """Everything step 2.1 checks, in this order: pins, permissions, pull_request_target, and the order of jobs."""
    return (
        pin_problems(workflow)
        + permission_problems(workflow)
        + pull_request_target_problems(workflow)
        + order_problems(workflow)
    )


if __name__ == "__main__":
    for file in ("ci-pilot.yml", "ci.yml"):
        print(f"{file}:")
        for line in workflow_problems(load_workflow(file)) or ["No problems found."]:
            print(" ", line)
