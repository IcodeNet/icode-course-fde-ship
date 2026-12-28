"""Step 2.4: rolling back. The deploy record says what an environment runs now and the last image that ran there
and passed its checks; a rollback is the same deploy, by digest, of that older image.

Everything here reads files beside this one: the deploy record and the rollback workflow. No GitHub, no cloud and no
network. Run it with `python main.py`.
"""

import json
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

HERE = Path(__file__).parent

FULL_SHA = r"^[0-9a-f]{40}$"
DIGEST = r"^sha256:[0-9a-f]{64}$"
# The workflow a person starts to roll back, with its two inputs: rollback.yml, beside this file.
ROLLBACK_WORKFLOW = "rollback.yml"


class Deploy(BaseModel):
    """One deployment in the firm's deploy record (step 2.3)."""

    environment: str
    commit: str = Field(pattern=FULL_SHA)
    digest: str = Field(pattern=DIGEST)
    run_id: int
    at: AwareDatetime
    status: Literal["succeeded", "failed"]


class RollbackError(Exception):
    """There is nothing to roll back, or nothing to roll back to."""


def deploy_record(name: str) -> list[Deploy]:
    """The deploys in a recorded deploy record beside this one, in the file's order."""
    entries = json.loads((HERE / name).read_text(encoding="utf-8"))["deploys"]
    return [Deploy.model_validate(entry) for entry in entries]


def history(deploys: list[Deploy], environment: str) -> list[Deploy]:
    """The deploys to one environment, oldest first by `at`. Two at the same moment are put in order by `run_id`:
    GitHub's run ids grow over time, so the later run is the later deploy, whatever order the record's lines are in.
    """
    found = (deploy for deploy in deploys if deploy.environment == environment)
    return sorted(found, key=lambda deploy: (deploy.at, deploy.run_id))


def running(deploys: list[Deploy], environment: str) -> Deploy | None:
    """What `environment` runs now: its latest deploy by history's order, whatever its status (a failed deploy still
    left its image running, which is why it needs a rollback). None when the environment has never been deployed."""
    found = history(deploys, environment)
    return found[-1] if found else None


def last_good(deploys: list[Deploy], environment: str) -> Deploy | None:
    """The image to roll `environment` back to: the latest deploy before the running one, by history's order, that
    succeeded and is of another digest than the running one. None when there is no such deploy.

    Only that environment's own deploys count: an image that succeeded in staging has not been proved in production.
    A deploy of the running digest is skipped, because deploying it again changes nothing.
    """
    found = history(deploys, environment)
    if not found:
        return None
    now = found[-1]
    # Every deploy before the running one is in `found`; the running one itself has the running digest.
    earlier = [deploy for deploy in found if deploy.status == "succeeded" and deploy.digest != now.digest]
    return earlier[-1] if earlier else None


def rollback_command(deploys: list[Deploy], environment: str) -> str:
    """The command that rolls `environment` back to last_good, through the same deploy as any other release:

    "gh workflow run rollback.yml -f environment=<environment> -f digest=<digest> -f from=<running digest>"

    `from` is the digest the person saw running. The workflow checks it again once it holds the environment's
    concurrency lock, so a release that finished in the meantime is not undone by an out-of-date target.

    Raises RollbackError "Nothing runs in <environment>, so there is nothing to roll back." when nothing has been
    deployed there, and "<environment> has no earlier image that succeeded there; fix forward instead." when
    last_good is None.
    """
    now = running(deploys, environment)
    if now is None:
        raise RollbackError(f"Nothing runs in {environment}, so there is nothing to roll back.")
    good = last_good(deploys, environment)
    if good is None:
        raise RollbackError(f"{environment} has no earlier image that succeeded there; fix forward instead.")
    return (
        f"gh workflow run {ROLLBACK_WORKFLOW} -f environment={environment} -f digest={good.digest} -f from={now.digest}"
    )


if __name__ == "__main__":
    record = deploy_record("deploys.json")
    for environment in ("staging", "production"):
        now, good = running(record, environment), last_good(record, environment)
        if now is not None:
            print(f"{environment} runs {now.digest[:19]}… (commit {now.commit[:12]}, {now.status}).")
        if good is not None:
            print(f"  The last good image before it: {good.digest[:19]}… (commit {good.commit[:12]}).")
        try:
            print(" ", rollback_command(record, environment))
        except RollbackError as error:
            print(" ", error)
