# The runbook

**The goal of this step:** write the firm's runbook as data, one entry for each task its team must be able to do without us, each with its command, who may run it and how to check it worked, and check every command against the pipeline that will run it and every alert in the plan against an entry that answers it, so that the runbook still works on the day someone needs it.

## Concept

Step 6.3 makes sure the firm's alerts fire when they should. An alert that fires at 3 o'clock on a Friday is only useful if the person who reads it knows what to do next. So is a failed deploy, a leaked key or a lost database. The pilot's "runbook" was a page the engineer wrote from memory. It said to deploy with a `hotfix.yml` workflow that the pipeline had never had, its rollback left out an input the workflow needs, and it restored the database with a command against a host the firm does not run.

A **runbook** is the list of the tasks that keep a service running, each written so that someone who did not build it can do it. [Course 1's step 6.8](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/67/README.md) ends with a handover note in prose. This step turns the note into data that a test can hold against the pipeline, so a runbook cannot quietly drift away from what it describes.

**Read alongside:** the Forward Deployed newsletter's edition 10, "Handover and hiring" (Tuesday 2 February 2027), as further reading beside [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone).

## Theory

**An entry.** `runbook.json` has one entry per task: its `task`, the `command` to run, `who` may run it (roles in `ROLES`: Midlands IT, the firm's IT provider; Priya Shah, its IT manager; Tom Reid, its practice manager) and a `check`, how the person knows it worked. A command can hold a placeholder in angle brackets, such as `<digest>`, which the person fills in before running it; each is one word, so the command splits the same way with it in place.

**The tasks.** Every runbook needs an entry for each of `TASKS`: deploy, roll back, rotate a secret, add a user and restore a backup. Each comes from a module of this course: Module 2 deploys and rolls back, Module 3 rotates secrets, Module 4 decides who is a user, and step 6.5 drills the restore. And every alert needs an entry that says how to answer it: `alert_names` reads each budget alert from step 6.2's plan, such as `aws_budgets_budget.intake forecast 100%`, and the runbook needs `answer aws_budgets_budget.intake forecast 100%`. An alert with no entry is a message that tells its reader something is wrong and nothing about what to do.

**Checked against the pipeline.** Deploys, rollbacks, rotations and restores run through the pipeline's own workflows (`deploy.yml`, `rollback.yml`, `rotate-secret.yml` and `restore.yml`, beside `main.py`), started by hand with GitHub's command-line tool. Its [manual for `gh workflow run`](https://cli.github.com/manual/gh_workflow_run) says "The given workflow file must support an `on.workflow_dispatch` trigger in order to be run in this way", and that inputs are given "Via `-f/--raw-field` or `-F/--field` flags", each as `key=value`. So `command_problems` splits the command as the shell would ([`shlex`](https://docs.python.org/3/library/shlex.html)), and for `gh workflow run <file>`:

- the file must be one of the pipeline's workflows: `hotfix.yml` is not;
- it must have `workflow_dispatch`, read by `dispatch_inputs` with the step's own YAML reader, `WorkflowLoader`: pyyaml's plain loader follows YAML 1.1, which reads `on`, `off`, `yes` and `no` as true or false, so an input named `on` would turn into `True`. `WorkflowLoader` takes only `true` and `false` as booleans, as GitHub does, so every input keeps its name;
- every input the command gives must be one the workflow declares, so a typo such as `digets` is found;
- and every input the workflow marks `required: true` must be given: the pilot's rollback leaves out `from`, the digest running now, which step 2.4's workflow checks before it rolls back.

Adding a user and looking at the month's costs are not pipeline tasks: they run with Azure's (`az`) or AWS's (`aws`) own tools, which the firm's team has, and are not checked further. Any other program, such as `psql` against a database host, is refused: the team does not have it, and it bypasses the pipeline's records.

**What the check does not see.** It checks that a command fits the pipeline, not that it is the right command for the task, and that a check is written, not that it is a good one: "check the app" passes, and a person reviewing the runbook still has to read it. An input written in one word, `--field=key=value`, is not read; the runbook writes the flag and its value apart. Step 6.5 asks for a person at the firm to have run every entry, which is where a wrong command is found.

## Check questions

```question
id: unknown-workflow
prompt: The pilot's runbook deploys with gh workflow run hotfix.yml. Why is it refused?
options:
  - Because hotfix.yml is not one of the pipeline's workflows, so the command fails on the day it is needed
  - Because gh cannot run workflows
  - Because a hotfix needs approval first
answer: Because hotfix.yml is not one of the pipeline's workflows, so the command fails on the day it is needed
explanation: >-
  The runbook is checked against the workflows the repository has. A command that names one it does not have is found
  in review, not during an incident.
```

```question
id: required-input
prompt: rollback.yml marks from as required. A runbook entry gives environment and digest only. What happens?
options:
  - It passes; from is filled in by GitHub
  - It is refused, because a required input is missing and the rollback would not start
  - Only a warning is shown
answer: It is refused, because a required input is missing and the rollback would not start
explanation: >-
  from is the digest running now, which the rollback checks before it acts. Leaving it out stops the rollback.
```

```question
id: alert-entry
prompt: Why does every budget alert in the plan need its own runbook entry?
options:
  - Because AWS will not send an alert without one
  - Because an alert tells its reader that something is wrong; the entry tells them what to do about it
  - Because entries are counted for the bill
answer: Because an alert tells its reader that something is wrong; the entry tells them what to do about it
explanation: >-
  Step 6.2's alerts reach Priya Shah or Tom Reid. Their entries say which report to open and who decides.
```

```question
id: why-data
prompt: In your own words, why is the runbook written as data and checked by a test, not as a page of prose?
answer: >-
  A page drifts: the pipeline changes and nobody updates it, until the day someone follows it and it fails. As data,
  each command is checked against the workflows and each alert against an entry on every change, so the runbook
  stays true while nobody is using it.
explanation: >-
  The same idea as the rest of the course: check before it matters, not after.
```

## Hands-on

`main.py` gives you `TASKS`, `WORKFLOWS`, `TOOLS`, `FIELD_FLAGS`, `ROLES`, `BUDGETS`, `load`, `pipeline`, `read_workflow`, `alert_names` and `demo()`, and the files: `runbook.json`, `runbook-pilot.json`, the four workflows and `plan.json`, step 6.2's plan. Write three functions, and read `test_main.py` first:

- `dispatch_inputs(text)`: the inputs a workflow takes when it is started by hand.
- `command_problems(command, workflows)`: one command against the pipeline.
- `runbook_problems(runbook, workflows, plan)`: every task, every alert, and each entry.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/66`): the firm's runbook passes, and the pilot's is refused.

## Recap and next

The runbook covers every task and every alert, and each command fits the pipeline. **Next:** step 6.5 runs the restore for real, against a recorded backup and the firm's targets, and hands over: every account, key and alert owned by the firm, and every entry run by someone there.
