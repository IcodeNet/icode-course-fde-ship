# Handover

**The goal of this step:** hand [the client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant) over to Midlands IT, the firm's IT provider: every `gh workflow run` command in the runbook checked against the pipeline's inputs as they are now, and a checklist that is closed only when the restore drill met the firm's targets, the firm owns everything and someone at the firm has run every entry, so that the day after the handover the service is run by the firm, without us.

## Concept

Step 7.7 makes sure the bill is covered and watched. This is the last step of the capstone and of the course: the firm signs off. [Step 6.4](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/66/README.md) checks a runbook against the pipeline once, and [step 6.5](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/68/README.md) drills a restore and checks who owns what. Between the two, the pipeline kept changing. A runbook written in January and a deploy workflow changed in February is the most common way a handover fails months later: the first time someone follows the runbook in an incident, the command it gives is refused.

## Theory

**In step with the pipeline.** `pipeline`, given, reads each workflow's `workflow_dispatch` inputs with step 6.4's loader. `out_of_step` takes each runbook entry that starts the pipeline (`gh workflow run <file>`) and names any input the command gives that the workflow no longer has, and any required input it does not give. `fields`, given, reads an input in each way `gh workflow run` accepts one: `-f digest=x`, and joined to its flag by `=`, as `--field=digest=x` or `-f=digest=x`. `runbook-old.json` is the runbook before the pipeline's last change: its deploy still passes `image`, which `deploy.yml` now calls `digest`, and its rollback leaves out `from`. The check runs on every change to the pipeline, so a renamed input fails the pull request that renames it, while the person who renamed it can still fix the runbook.

**The checklist.** `open_items` lists what stops the firm signing off, in the order a reviewer reads it:

- **the drill.** Step 6.5's result, in `handover.json`: the service back within 120 minutes (the firm's recovery time objective) and at most 15 minutes of data lost (its recovery point objective). Exactly on a line meets it.
- **ownership.** Every account, subscription, organisation and budget in `handover.json` owned by an address at the firm. The check reads only that list, so the list is reviewed with the firm's IT provider: anything left off it is not checked.
- **tried.** Every runbook entry run by someone at the firm.
- **in step.** Every line of `out_of_step`.

Each item is something a person at the firm can close. An empty list is the handover: nothing in the service depends on the engineer who built it. [Course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone) runs a whole engagement and assembles the handover pack around this list. [The portfolio repository](https://github.com/IcodeNet/icode-law-intake-assistant) carries the service on from here, as a project a business can run.

## Check questions

```question
id: renamed-input
prompt: The pipeline renamed deploy.yml's input image to digest. The runbook still says -f image=<digest>. When should this be found?
options:
  - When someone follows the runbook in an incident
  - In the pull request that renamed the input, by a check of the runbook against the pipeline
  - At the next yearly review
answer: In the pull request that renamed the input, by a check of the runbook against the pipeline
explanation: >-
  out_of_step names the old input and the required one that is missing, while the change is still being reviewed.
```

```question
id: drill-line
prompt: The drill brought the service back in exactly 120 minutes. Is the item open?
options:
  - Yes, the target must be beaten
  - No, the firm allows up to 120 minutes, so exactly 120 meets it
  - Only if data was lost
answer: No, the firm allows up to 120 minutes, so exactly 120 meets it
explanation: >-
  The recovery time objective is the most delay the firm accepts; only more than it is open.
```

```question
id: signed-off
prompt: In your own words, what does an empty checklist prove, and what does it not?
answer: >-
  It proves the firm owns every account and budget, has run every runbook entry itself, has restored within its
  targets, and that the runbook matches the pipeline today. It does not prove the next change will keep it so, which
  is why the checks run on every change.
explanation: >-
  A handover is a state that has to be kept, not a meeting that happened once.
```

## Hands-on

`main.py` gives you `WORKFLOWS`, `FIELD_FLAGS`, `RTO_MINUTES`, `RPO_MINUTES`, `FIRM`, `WorkflowLoader`, `load`, `pipeline`, `is_firms`, `fields` and `demo()`, and the three workflows, `runbook.json`, `runbook-old.json`, `handover.json` and `handover-pilot.json`. Write two functions, and read `test_main.py` first:

- `out_of_step(runbook, workflows)`: each pipeline command against the workflows' inputs now.
- `open_items(handover, runbook, workflows)`: the checklist's open items.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/77`): the handover can be signed off, and the first proposal has six open items.

## Recap and next

The intake assistant is the firm's: in step with its pipeline, restored within its targets, owned and run by its own people. **Next:** step 7.9 goes back over the capstone and the course.
