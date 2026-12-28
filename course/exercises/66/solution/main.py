"""Step 6.4: the runbook. Every task the firm's team must be able to do without us, as data: the command, who may
run it and how to check it worked; each command checked against the pipeline's own workflows, and every budget alert
in the plan with an entry that says how to answer it.

Everything here reads files beside this one: the runbooks, the pipeline's workflows (read with pyyaml) and a
recorded plan. No GitHub, no cloud and no network. Run it with `python main.py`.
"""

import json
import re
import shlex
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

HERE = Path(__file__).parent

# The tasks every runbook must have an entry for, in this order. Each alert in the plan adds "answer <alert>".
TASKS = ("deploy", "roll back", "rotate a secret", "add a user", "restore a backup")
# The pipeline's workflows: the files beside this one that the firm's repository holds in .github/workflows.
WORKFLOWS = ("deploy.yml", "rollback.yml", "rotate-secret.yml", "restore.yml")
# The command-line tools the firm's team has: GitHub's (gh), Azure's (az) and AWS's (aws).
TOOLS = ("az", "aws", "gh")
# The flags of `gh workflow run` that give a workflow an input, as key=value.
FIELD_FLAGS = frozenset({"-f", "--raw-field", "-F", "--field"})
# Who may run an entry: the firm's roles.
ROLES = {
    "it-provider": "Midlands IT, the firm's IT provider",
    "it-manager": "Priya Shah, the firm's IT manager",
    "practice-manager": "Tom Reid, the firm's practice manager",
}
# The budget types, and how each cloud names a forecast alert's threshold_type (step 6.2).
BUDGETS = {"aws_budgets_budget": "FORECASTED", "azurerm_consumption_budget_resource_group": "Forecasted"}


def load(name: str) -> dict[str, Any]:
    """A JSON file beside this one."""
    data: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return data


def pipeline() -> dict[str, str]:
    """The pipeline's workflows, by file name, as text."""
    return {name: (HERE / name).read_text(encoding="utf-8") for name in WORKFLOWS}


class WorkflowLoader(yaml.SafeLoader):  # type: ignore[misc]
    """pyyaml's safe loader with YAML 1.2's booleans, as GitHub reads a workflow: only true and false are booleans,
    so a key or an input named on, off, yes or no stays a name."""


WorkflowLoader.yaml_implicit_resolvers = {
    first: [(tag, pattern) for tag, pattern in resolvers if tag != "tag:yaml.org,2002:bool"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
WorkflowLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF")
)


def read_workflow(text: str) -> dict[str, Any]:
    """A workflow read with WorkflowLoader, so `on` and an input named `on` stay names. (A YAML 1.1 loader would read
    them as True; one left so by another loader is put back under "on".)"""
    workflow: dict[Any, Any] = yaml.load(text, Loader=WorkflowLoader) or {}
    if True in workflow:
        workflow["on"] = workflow.pop(True)
    return workflow


def alert_names(plan: dict[str, Any]) -> list[str]:
    """Each budget alert in the plan as "<address> <actual or forecast> <threshold>%", in the plan's order. Step 6.2
    reads alerts in full; this reads only what a runbook entry is named by."""
    names = []
    for change in plan.get("resource_changes") or []:
        after = change["change"].get("after")
        if change.get("mode") != "managed" or change.get("type") not in BUDGETS or after is None:
            continue
        for note in after.get("notification") or []:
            forecast = BUDGETS[change["type"]] in (note.get("notification_type"), note.get("threshold_type"))
            names.append(f"{change['address']} {'forecast' if forecast else 'actual'} {note['threshold']}%")
    return names


def dispatch_inputs(text: str) -> dict[str, bool] | None:
    """The inputs a person can give a workflow when they start it by hand: each name under
    on.workflow_dispatch.inputs, with True when it is `required: true`, else False. {} for workflow_dispatch with no
    inputs; None when the workflow has no workflow_dispatch, so it cannot be started by hand. `on` may also be a
    list of event names or one name ("workflow_dispatch"), which has no inputs."""
    on = read_workflow(text).get("on")
    if on == "workflow_dispatch" or (isinstance(on, list) and "workflow_dispatch" in on):
        return {}
    if not isinstance(on, dict) or "workflow_dispatch" not in on:
        return None
    inputs = (on["workflow_dispatch"] or {}).get("inputs") or {}
    return {name: (settings or {}).get("required") is True for name, settings in inputs.items()}


def command_problems(command: str, workflows: dict[str, str]) -> list[str]:
    """What is wrong with one runbook command, read as the shell splits it (shlex). Empty means nothing.

    - nothing to run: "there is no command."
    - a program not in TOOLS: "<program> is not a tool the firm's team has; use az, aws or gh."
    - gh other than `gh workflow run <file>`: "only gh workflow run starts the pipeline."
    - a workflow not in `workflows`: "the pipeline has no workflow <file>."
    - one with no workflow_dispatch (dispatch_inputs is None): "<file> cannot be started by hand."
    - otherwise, each input given with a flag in FIELD_FLAGS (the flag, then key=value; a value with no "=" gives no
      input) that the workflow does not
      have: "<file> has no input <key>.", in the command's order; then each required input it does not give:
      "<file> needs <key>, and the command does not give it.", in the workflow's order.
    az and aws commands are not checked further: the pipeline does not run them. Neither is an input written as
    --field=key=value, in one word: the runbook writes the flag and its value apart."""
    words = shlex.split(command)
    if not words:
        return ["there is no command."]
    if words[0] not in TOOLS:
        return [f"{words[0]} is not a tool the firm's team has; use az, aws or gh."]
    if words[0] != "gh":
        return []
    if words[1:3] != ["workflow", "run"] or len(words) < 4:
        return ["only gh workflow run starts the pipeline."]
    name = words[3]
    if name not in workflows:
        return [f"the pipeline has no workflow {name}."]
    inputs = dispatch_inputs(workflows[name])
    if inputs is None:
        return [f"{name} cannot be started by hand."]
    given = [
        value.partition("=")[0]
        for flag, value in zip(words[4:], words[5:], strict=False)
        if flag in FIELD_FLAGS and "=" in value
    ]
    problems = [f"{name} has no input {key}." for key in given if key not in inputs]
    problems += [
        f"{name} needs {key}, and the command does not give it."
        for key, required in inputs.items()
        if required and key not in given
    ]
    return problems


def runbook_problems(runbook: dict[str, Any], workflows: dict[str, str], plan: dict[str, Any]) -> list[str]:
    """Why the runbook cannot be handed over. Empty means it can.

    First, each task with no entry (an entry's "task" is the task's name), in order: TASKS, then "answer <alert>"
    for each of alert_names(plan): "The runbook has no entry to <task>." Then, for each entry in the runbook's
    order, prefixed with "<task>: ":
    - no one in "who": "nobody may run it; name a role."; or each name in "who" not in ROLES: "<name> is not one of
      the firm's roles."
    - an empty or blank "check": "it says nothing about how to check it worked."
    - each of command_problems for its "command"."""
    entries = runbook.get("entries") or []
    named = {entry.get("task") for entry in entries}
    wanted = [*TASKS, *(f"answer {alert}" for alert in alert_names(plan))]
    problems = [f"The runbook has no entry to {task}." for task in wanted if task not in named]
    for entry in entries:
        task = entry.get("task")
        who = entry.get("who") or []
        found = [] if who else ["nobody may run it; name a role."]
        found += [f"{name} is not one of the firm's roles." for name in who if name not in ROLES]
        if not str(entry.get("check") or "").strip():
            found.append("it says nothing about how to check it worked.")
        found += command_problems(str(entry.get("command") or ""), workflows)
        problems += [f"{task}: {line}" for line in found]
    return problems


def demo() -> None:
    """The firm's runbook, and the one the pilot's engineer wrote from memory."""
    workflows, plan = pipeline(), load("plan.json")
    for name in ("runbook.json", "runbook-pilot.json"):
        print(f"{name}:")
        for line in runbook_problems(load(name), workflows, plan) or ["Every task and every alert has an entry."]:
            print(" ", line)


if __name__ == "__main__":
    demo()
