"""Tests for step 6.4. The given runbooks, workflows and plan, and ones written here, read as data: no GitHub, no
cloud and no network."""

import pytest

from main import TASKS, alert_names, command_problems, dispatch_inputs, load, pipeline, runbook_problems

WORKFLOWS = pipeline()
PLAN = load("plan.json")
ALERTS = alert_names(PLAN)
READY = "curl --fail --silent https://intake.acme-law.example/readyz"


def entry(task, command="aws sts get-caller-identity", who=("it-provider",), check=READY):
    return {"task": task, "command": command, "who": list(who), "check": check}


def complete(*replace):
    """A runbook with an entry for every task and alert, with some entries replaced."""
    entries = {task: entry(task) for task in [*TASKS, *(f"answer {alert}" for alert in ALERTS)]}
    for item in replace:
        entries[item["task"]] = item
    return {"entries": list(entries.values())}


# dispatch_inputs: what a person can give a workflow they start by hand.


def test_the_deploy_workflows_inputs():
    assert dispatch_inputs(WORKFLOWS["deploy.yml"]) == {"environment": True, "digest": True}
    assert dispatch_inputs(WORKFLOWS["rotate-secret.yml"]) == {"secret": True, "reason": False}


def test_a_workflow_with_no_workflow_dispatch_cannot_be_started_by_hand():
    assert dispatch_inputs("on:\n  push:\n    branches: [main]\njobs: {}\n") is None
    assert dispatch_inputs("on: [push, pull_request]\njobs: {}\n") is None


def test_workflow_dispatch_with_no_inputs_has_none():
    assert dispatch_inputs("on: workflow_dispatch\njobs: {}\n") == {}
    assert dispatch_inputs("on: [push, workflow_dispatch]\njobs: {}\n") == {}
    assert dispatch_inputs("on:\n  workflow_dispatch:\njobs: {}\n") == {}


def test_required_only_when_it_says_true():
    text = (
        "on:\n  workflow_dispatch:\n    inputs:\n      a:\n        required: false\n      b:\n"
        "      c:\n        required: true\n"
    )
    assert dispatch_inputs(text) == {"a": False, "b": False, "c": True}


# command_problems: each command against the pipeline.


def test_a_deploy_with_every_input_passes():
    command = "gh workflow run deploy.yml -f environment=production -f digest=<digest>"
    assert command_problems(command, WORKFLOWS) == []


def test_an_input_named_on_stays_a_name():
    text = (
        "on:\n  workflow_dispatch:\n    inputs:\n"
        "      on:\n        required: true\n      yes:\n        required: false\n"
    )
    assert dispatch_inputs(text) == {"on": True, "yes": False}
    assert command_problems("gh workflow run x.yml -f on=staging", {"x.yml": text}) == []


def test_a_field_with_no_value_gives_no_input():
    assert command_problems("gh workflow run deploy.yml -f environment -f digest", WORKFLOWS) == [
        "deploy.yml needs environment, and the command does not give it.",
        "deploy.yml needs digest, and the command does not give it.",
    ]


def test_every_field_flag_counts():
    command = "gh workflow run deploy.yml --raw-field environment=staging -F digest=<digest> --ref main"
    assert command_problems(command, WORKFLOWS) == []
    assert command_problems("gh workflow run deploy.yml --field environment=staging -f digest=x", WORKFLOWS) == []


def test_a_workflow_the_pipeline_does_not_have_is_refused():
    assert command_problems("gh workflow run hotfix.yml -f digest=<digest>", WORKFLOWS) == [
        "the pipeline has no workflow hotfix.yml."
    ]


def test_a_workflow_that_cannot_be_started_by_hand_is_refused():
    workflows = {**WORKFLOWS, "ci.yml": "on:\n  pull_request:\njobs: {}\n"}
    assert command_problems("gh workflow run ci.yml", workflows) == ["ci.yml cannot be started by hand."]


def test_an_input_the_workflow_does_not_have_and_a_missing_one_are_named():
    command = "gh workflow run rollback.yml -f environment=production -f digets=<digest> -f from=<running-digest>"
    assert command_problems(command, WORKFLOWS) == [
        "rollback.yml has no input digets.",
        "rollback.yml needs digest, and the command does not give it.",
    ]


def test_an_optional_input_may_be_left_out():
    assert command_problems("gh workflow run rotate-secret.yml -f secret=acme-law/intake/model-key", WORKFLOWS) == []


def test_every_missing_required_input_is_named_in_the_workflows_order():
    assert command_problems("gh workflow run rollback.yml", WORKFLOWS) == [
        "rollback.yml needs environment, and the command does not give it.",
        "rollback.yml needs digest, and the command does not give it.",
        "rollback.yml needs from, and the command does not give it.",
    ]


def test_a_value_is_not_read_as_an_input():
    # "digest=x" after --ref is the ref's value, not an input.
    command = "gh workflow run deploy.yml -f environment=staging --ref digest=x"
    assert command_problems(command, WORKFLOWS) == ["deploy.yml needs digest, and the command does not give it."]


def test_another_gh_command_does_not_start_the_pipeline():
    assert command_problems("gh run rerun 123", WORKFLOWS) == ["only gh workflow run starts the pipeline."]
    assert command_problems("gh workflow run", WORKFLOWS) == ["only gh workflow run starts the pipeline."]


def test_az_and_aws_are_tools_the_team_has():
    assert command_problems("az ad group member add --group acme-law-intake-staff --member-id x", WORKFLOWS) == []
    assert command_problems("aws rds describe-db-instances", WORKFLOWS) == []


@pytest.mark.parametrize("program", ["psql", "ssh", "terraform", "./deploy.sh"])
def test_any_other_program_is_not_a_tool_the_team_has(program):
    assert command_problems(f"{program} --help", WORKFLOWS) == [
        f"{program} is not a tool the firm's team has; use az, aws or gh."
    ]


@pytest.mark.parametrize("command", ["", "   "])
def test_no_command_is_named(command):
    assert command_problems(command, WORKFLOWS) == ["there is no command."]


# runbook_problems: every task, every alert, and each entry.


def test_the_plans_alerts_are_named_for_the_runbook():
    assert ALERTS == [
        "aws_budgets_budget.intake actual 80%",
        "aws_budgets_budget.intake actual 100%",
        "aws_budgets_budget.intake forecast 100%",
        "azurerm_consumption_budget_resource_group.model actual 80%",
        "azurerm_consumption_budget_resource_group.model forecast 100%",
    ]


def test_the_firms_runbook_passes():
    assert runbook_problems(load("runbook.json"), WORKFLOWS, PLAN) == []


def test_the_pilots_runbook_is_refused():
    found = runbook_problems(load("runbook-pilot.json"), WORKFLOWS, PLAN)
    assert found == [
        "The runbook has no entry to rotate a secret.",
        "The runbook has no entry to add a user.",
        *(f"The runbook has no entry to answer {alert}." for alert in ALERTS),
        "deploy: engineer is not one of the firm's roles.",
        "deploy: the pipeline has no workflow hotfix.yml.",
        "roll back: it says nothing about how to check it worked.",
        "roll back: rollback.yml needs from, and the command does not give it.",
        "restore a backup: psql is not a tool the firm's team has; use az, aws or gh.",
    ]


def test_a_complete_runbook_passes_and_a_missing_alert_is_named():
    assert runbook_problems(complete(), WORKFLOWS, PLAN) == []
    entries = [item for item in complete()["entries"] if item["task"] != f"answer {ALERTS[2]}"]
    assert runbook_problems({"entries": entries}, WORKFLOWS, PLAN) == [
        "The runbook has no entry to answer aws_budgets_budget.intake forecast 100%."
    ]


def test_an_entry_nobody_may_run_is_named():
    found = runbook_problems(complete(entry("deploy", who=())), WORKFLOWS, PLAN)
    assert found == ["deploy: nobody may run it; name a role."]


@pytest.mark.parametrize("check", ["", "  ", None])
def test_an_entry_with_no_check_is_named(check):
    found = runbook_problems(complete(entry("add a user", check=check)), WORKFLOWS, PLAN)
    assert found == ["add a user: it says nothing about how to check it worked."]


def test_each_role_is_checked_and_the_problems_keep_their_order():
    item = entry("roll back", "gh workflow run rollbak.yml", who=("it-provider", "contractor"), check="")
    assert runbook_problems(complete(item), WORKFLOWS, PLAN) == [
        "roll back: contractor is not one of the firm's roles.",
        "roll back: it says nothing about how to check it worked.",
        "roll back: the pipeline has no workflow rollbak.yml.",
    ]


def test_a_plan_with_no_budgets_asks_only_for_the_tasks():
    runbook = {"entries": [entry(task) for task in TASKS]}
    assert runbook_problems(runbook, WORKFLOWS, {"resource_changes": []}) == []
