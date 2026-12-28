# The eval gate as a job

## Concept

Steps 2.1 to 2.4 check the code, the image, who may deploy and what to go back to. None of them checks the one thing the firm actually bought: that the assistant still reads enquiries well. A change to a prompt, a model version or a library can pass every unit test and still get key dates wrong. [Course 5](https://github.com/IcodeNet/icode-course-fde-evals) built a regression gate for exactly that: a suite of golden cases scored on recorded outputs, compared with a baseline, ending in pass, block or inconclusive. This step makes the pipeline run that gate on the commit it is about to deploy, and makes sure no deploy job can start when the gate says no.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**Course 5's gate, as a job.** [Course 5's step 3.4](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/course/exercises/36/README.md) runs the gate on every pull request: its suite writes `report.json`, with a `result`, its `reasons`, the golden set's version and the `commit` it judged, and `gate_exit` turns the result into the job's exit code, so a block fails the job. This step does not teach the gate again. It puts the same job, `eval-gate`, into the deploy pipeline, on the recorded outputs, so it calls no model and costs nothing, and it decides what the deploy jobs may do with its result.

**How GitHub decides whether a job runs.** A job's `needs` lists the jobs it waits for. If one of them fails or is skipped, the job is skipped too, and so is every job after it in the chain, unless a job's own `if:` says to go on ([workflow syntax: needs](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)). An `if:` with no **status check function** in it is read as `success()`. The other three change that ([expressions: status check functions](https://docs.github.com/en/actions/reference/workflows-and-actions/expressions)):

| In `if:` | The job runs |
|---|---|
| nothing, or `success()` | only when every job before it succeeded |
| `always()` | whatever happened, even when the run was cancelled |
| `!cancelled()` | whatever happened, unless the run was cancelled (GitHub's advice in place of `always()`) |
| `failure()` | only when a job before it, in the whole chain, failed |

So a deploy job that waits for `eval-gate` is skipped when the gate fails, with nothing more to write. `gate_problems` refuses four mistakes that undo that:

- **A deploy that does not wait for the gate.** It runs as soon as its own needs are done, gate or no gate. Waiting through another job counts: production waits for staging, which waits for the gate.
- **A status check in a deploy job's `if:`.** `always()` or `!cancelled()`, often added to make a deploy "more reliable", makes it run after a failed gate. They belong on jobs that deploy nothing, such as `notify` in `pipeline.yml`, which tells the team how the run ended. `!success()` is one too: an `if:` with any status function in it loses the implicit `success()`, so `!success()` runs exactly when something before it did not succeed. One expression gets one answer however it is written: spaces do not matter (`! cancelled()` is `!cancelled()`), and `!(success())` and `success() == false` are `!success()`. So the check refuses any status function in a deploy's `if:` other than a plain `success()`, negated or compared included; the simulator reads `!failure()` as "no job before it failed".
- **`continue-on-error` on the gate, or on one of its steps.** On the job, GitHub then does not fail the run when the gate fails, so anyone who reads the run's result sees no failure after a block. On a step, it is worse and more common, because people add it to one "flaky" step: GitHub's [workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) says a step's `continue-on-error: true` is there "to allow a job to pass when this step fails", so `eval-gate` succeeds on a block and every deploy that waits for it runs. The check refuses any value but `false`, at either level, including an expression such as `${{ true }}`: GitHub works an expression out only when the run starts, so the file cannot show that it is false.
- **A gate job that never lets the gate decide.** `python gate_exit.py report.json || true` (the shell's way to ignore a failure, the same "flaky step" fix as `continue-on-error`), the gate step under an `if:` that can be false, or a job with no `gate_exit.py` step at all: each ends in success whatever the report says. So `eval-gate` must have a step whose whole command is Python running `gate_exit.py` in the foreground, with no `if:`: `echo gate_exit.py` names it without running it, a trailing `&` runs it in the background, so the step ends before the gate decides, a `!` before it turns its exit code round, and a redirect such as `true>/tmp/gate_exit.py` only writes a file. Redirects after the gate's own arguments (`> gate.log`, `2>/dev/null`, `> gate.log 2>&1`, `&> gate.log`, `< report.json`) are fine: they do not change its exit code.

**What the check does not see.** It reads the workflow, not the scripts it runs: a `gate_exit.py` that always exits 0, or a `report.json` written by hand, passes it. That is why the deploy script checks the report again, below, and why changes to the gate's own files deserve a reviewer of their own.

`simulate` plays a run offline: it takes the jobs that fail, and decides how every other job ends by the rules in the table. It is a model of GitHub's rules for these forms of `if:`, not GitHub itself: it reads any other expression as true, has no cancelled runs and leaves out `continue-on-error`. That is enough to see the difference between the firm's pipeline and the pilot's when the gate fails.

**Only a pass, for this commit, deploys.** The deploy script checks the gate's report once more before it changes anything. `deploy_refusal` is that check, and it is stricter than a pull request's gate in two ways:

- **The commit must match.** A report from another commit, even one that passed, says nothing about this image. The gate runs in the same pipeline run as the build, on the same commit, so this only fails when something is wired wrong, which is the case it exists to catch.
- **Inconclusive never deploys.** In course 5, a gate-policy owner may accept an inconclusive result so that a pull request can merge. Production is different: an inconclusive result means nobody knows whether the assistant got worse, and the firm's rule is that production gets only what the gate passed.

No report at all is the same as a block: a gate that did not run is not a gate that passed.

## Check questions

```question
id: always-on-deploy
prompt: >-
  Someone adds "if: always()" to deploy-production so that it "runs even when a flaky test fails". What changes?
options:
  - Nothing; always() only affects steps
  - deploy-production now runs after a failed eval gate, and after any other failure before it
  - The gate runs twice
answer: deploy-production now runs after a failed eval gate, and after any other failure before it
explanation: >-
  always() replaces the default success() check, so the job no longer cares how the jobs before it ended. A flaky
  check needs fixing, or quarantining as course 5's step 3.3 does for eval cases, not a deploy that ignores every
  failure.
```

```question
id: notify-always
prompt: >-
  The firm's notify job has "if: always()". Why is that fine when the same condition on a deploy job is not?
options:
  - Because notify runs last
  - Because notify deploys nothing; it only tells the team how the run ended, which they need most when something failed
  - Because GitHub ignores always() on the last job
answer: Because notify deploys nothing; it only tells the team how the run ended, which they need most when something failed
explanation: >-
  A status check function is a tool for jobs that must run after a failure: reports, alerts, clean-up. A deploy is
  never one of them.
```

```question
id: inconclusive-deploy
prompt: The gate's report for this commit says inconclusive, and a gate-policy owner accepted it so the pull request could merge. Does the pipeline deploy it to production?
options:
  - Yes, because the owner accepted it
  - No; an accepted inconclusive result lets a pull request merge, but production gets only what the gate passed
answer: No; an accepted inconclusive result lets a pull request merge, but production gets only what the gate passed
explanation: >-
  Merging keeps the work moving; production is what the firm's staff use. The firm can run more cases and gate
  again.
```

```question
id: report-commit
prompt: In your own words, why does deploy_refusal compare the report's commit with the commit being deployed?
answer: >-
  A report is evidence about one commit. If the pipeline picked up a report from another run or another commit, a
  pass there would say nothing about this image, so the deploy must refuse it.
explanation: >-
  The same idea as promotion by digest: evidence counts only for the exact thing it was gathered on.
```

## Hands-on

`main.py` gives you `load`, `needs`, `upstream` (step 2.1's), `deploy_jobs`, `GATE` and the pattern `STATUS_CHECK`. `pipeline.yml` is the firm's whole pipeline, `pipeline-pilot.yml` the pilot's, and `report-pass.json` and `report-block.json` are two recorded gate reports in course 5's shape. Write three functions, and read `test_main.py` first:

- `gate_problems(workflow)` names what lets a deploy go ahead after a failed gate.
- `simulate(workflow, failing)` plays a run in which the jobs in `failing` fail.
- `deploy_refusal(report, commit)` says why a commit may not deploy on this report, or `None`.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/28`): with a failed gate, the pilot's pipeline still deploys to staging and production, and the firm's deploys nothing and still tells the team.

## Recap and next

The pipeline now runs course 5's gate on the commit it deploys, skips every deploy when the gate fails, and deploys only a pass for that exact commit. **Next:** the Module 2 recap.
