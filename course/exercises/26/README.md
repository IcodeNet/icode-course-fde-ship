# Rolling back

## Concept

Step 2.3 sends production only the image staging ran, with a person's approval. That makes a bad release rarer, not impossible: production has real enquiries, real load and real staff, and some mistakes only show there. When one does, the firm's IT team needs a way back that is fast, works at three in the morning, and cannot make things worse. The pilot's way back was "build the old commit again", which takes as long as a release and gives an untested image (step 2.3). This step chooses the image to go back to from the deploy record, and rolls back through the same pipeline as any release, with that older digest.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**What runs now.** The deploy record (`deploys.json`, step 2.3's shape) lists each deployment with its time and status. What an environment runs now is its **latest** deploy by time, whatever its status: a deploy whose checks failed afterwards has still left its image running, and that is exactly the case for a rollback. Order the record by `at`, not by where a line sits in the file: records are merged, copied and edited, and a line out of place must not change the answer. Two deploys can share a moment; then the one with the larger `run_id` is the later, because GitHub's run ids grow over time. `at` is a moment with its time zone, so `15:30+01:00` and `14:30Z` are the same moment, and Pydantic compares them as moments.

**What to go back to.** The **last good** image is the latest deploy before the running one, in the same environment, that **succeeded**, and is of a different digest:

- **Succeeded**, because a release that failed its checks is not a place to go back to: rolling back onto it trades one failure for another.
- **In the same environment**, because an image that passed staging has not been proved in production, where data, settings and load differ.
- **A different digest**, because deploying the running image again changes nothing; if a release was redeployed, the target is the one before it.

When there is none (the first release of a service, say), there is nothing safe to roll back to, and the team **fixes forward**: a new release with the fix, through the whole pipeline.

**The same pipeline, an older digest.** A rollback is a deployment like any other, so it goes through the same deploy script, as the same environment, signed in with step 2.2's OIDC role. `rollback.yml` runs when a person starts it (the `workflow_dispatch` event) with three inputs: the environment, a choice of `staging` or `production`, the digest to go back to, and `from`, the digest the person saw running ([workflow syntax: workflow_dispatch inputs](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)). The job's `environment` is `${{ inputs.environment }}` (GitHub allows the `inputs` context there), so a production rollback waits for production's required reviewer, like a release. That is a choice the firm makes on purpose: one more minute, and a second pair of eyes, during an incident. Module 6's runbook, coming soon ([course plan](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/docs/course-plan.md)), says who may approve it. The rollback job is in the same `concurrency` group as the release's deploy to that environment (`deploy-${{ inputs.environment }}`, step 2.3), so it waits for a release that is running instead of racing it, and production cannot end on the bad image after the rollback. `rollback_command` gives the command that starts it with [GitHub's CLI](https://cli.github.com/manual/gh_workflow_run):

```sh
gh workflow run rollback.yml -f environment=production -f digest=sha256:b2b2… -f from=sha256:d4d4…
```

**Checked again, under the lock.** The person chose the target from the record as it was when they looked. By the time the rollback job starts, a release may have finished (it waits in the same `concurrency` group), and a rollback to the old target would undo it. And the workflow itself takes any digest it is given: staging has no reviewer, so without a check, anyone who may run workflows could put any image in the registry onto staging, skipping the scan and the eval gate, and the record would then show a staging success for it. So the person also passes `from`, the digest they saw running, and the job's first step that runs a command, after the checkout and the sign-in to AWS, `./scripts/check-rollback.sh` (the firm's script, like `deploy.sh`), refuses unless the environment still runs `from` and the target is a deploy that succeeded in that environment in the record. It runs inside the job, so inside the lock.

The inputs are typed by a person, so the workflow hands them to the shell as environment variables, never pasted into the command with `${{ }}`: GitHub's guidance against script injection, where a value that holds shell syntax would run as code ([secure use: an intermediate environment variable](https://docs.github.com/en/actions/reference/security/secure-use#use-an-intermediate-environment-variable)). The deploy script refuses anything that is not a digest.

**What a rollback cannot undo.** It changes the image, not the data. If the release changed the database (a new column, a renamed table), the older image must still work with the database as it is now. So each release changes the database in steps that the image before it can live with: add the new column first and use it in the next release, and only remove the old one when no image that might be rolled back to still reads it. Module 6's runbook gives the restore of a backup for the case a rollback cannot reach.

## Check questions

```question
id: failed-target
prompt: Production runs D, which failed its checks. The record before it holds C (failed), B (succeeded) and A (succeeded). What does the rollback deploy?
options:
  - C, the one just before D
  - B, the latest earlier release that succeeded in production
  - A, the oldest release
answer: B, the latest earlier release that succeeded in production
explanation: >-
  A release that failed its checks is not a safe place to go back to. The latest that succeeded is the closest known
  good state.
```

```question
id: staging-not-proof
prompt: Why does the rollback ignore images that succeeded only in staging?
options:
  - Because staging is slower
  - Because an image proved in staging has not run on production's data, settings and load, so it is not a known good state for production
  - Because staging images are deleted
answer: Because an image proved in staging has not run on production's data, settings and load, so it is not a known good state for production
explanation: >-
  "Last good" means good where you are going back to.
```

```question
id: why-same-pipeline
prompt: Why is a rollback the same deploy with an older digest, rather than building the old commit again?
options:
  - Because building is not allowed during an incident
  - Because the older digest is the exact image that ran well, it deploys in the time a deploy takes, and the usual sign-in, approval and record apply
  - Because GitHub keeps only one image
answer: Because the older digest is the exact image that ran well, it deploys in the time a deploy takes, and the usual sign-in, approval and record apply
explanation: >-
  A rebuild is a new, untested image, and takes as long as a release. The digest brings back what ran.
```

```question
id: database-rollback
prompt: In your own words, why must each release change the database in steps the image before it can live with?
answer: >-
  A rollback brings back the old image but leaves the database as the new release changed it. If the new release
  removed or renamed something the old image reads, the old image breaks too, and the rollback fails.
explanation: >-
  Add first, use later, remove last, so any image that might be rolled back to still works.
```

## Hands-on

`main.py` gives you `Deploy`, `RollbackError`, `deploy_record`, `history` (one environment's deploys, oldest first) and `ROLLBACK_WORKFLOW`. `deploys.json` is the firm's record, in which production's latest release failed, and `rollback.yml` the workflow a person starts. Write three functions, and read `test_main.py` first:

- `running(deploys, environment)` is what an environment runs now.
- `last_good(deploys, environment)` is the image to go back to, or `None`.
- `rollback_command(deploys, environment)` is the command that starts the rollback, or a clear `RollbackError`.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/26`): production runs a release that failed, and the command goes back to the one before the failure.

## Recap and next

You can say what each environment runs, choose the last image that ran well there, and roll back through the same pipeline with its digest, knowing what a rollback cannot undo. **Next:** step 2.5. Everything so far checks the code and the image; nothing yet checks that the assistant's answers are still good before a deploy.
