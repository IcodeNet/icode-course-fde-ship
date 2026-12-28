# Environments, approvals and promotion

## Concept

Step 2.2 lets the production deploy job into the firm's cloud because its token says `environment: production`. That is only as safe as the environment itself: who decides that a change goes to production, and from which branch? And the pilot's way of reaching production built the image again from the branch, so what production ran was never the image that staging had tested. This step makes the firm's IT manager approve each production deployment, and makes production run exactly the image staging ran, named by its digest.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**Environments.** An **environment** is a named copy of the service: here **staging**, the firm's rehearsal copy with invented data, and **production**, the one its staff use. In GitHub, an [environment](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) is also a set of rules: a job that names it with `environment: production` waits until every one of its **protection rules** passes before it goes to a runner, and only then can it read the environment's own secrets. The rules this step relies on:

- **Required reviewers:** up to six people or teams; one of them must approve the job. With **prevent self-reviews** on, whoever started the deployment cannot approve it. That makes it two people only when administrators cannot skip the rules too: GitHub says that "by default, administrators can bypass the protection rules and force deployments to specific environments", so the firm turns that off in the environment's settings.
- **Deployment branches:** no restriction, protected branches only, or selected branches and tags. With no restriction, a workflow on any branch can name `environment: production`, and its token then carries step 2.2's production subject.

So step 2.2's trust policy and these rules work together: AWS's own guidance, when a trust policy names a GitHub environment, is to protect that environment and restrict which branches deploy to it ([AWS: a role for GitHub's OIDC provider](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html#idp_oidc_Create_GitHub)). One fact about plans: in a private repository, as the firm's is, required reviewers need GitHub Enterprise; on the Free, Pro and Team plans they work in public repositories only. The page above lists what each plan has.

**Reading the rules.** A workflow file cannot show its environments' rules: they live in the repository's settings. GitHub's REST API (its web interface for programs: a program asks for an address and gets JSON back) lists them: `GET /repos/acme-law/intake/environments` answers with each environment's `protection_rules` (a `required_reviewers` rule has `reviewers` and `prevent_self_review`) and its `deployment_branch_policy`, which is `null` for no restriction ([REST: deployment environments](https://docs.github.com/en/rest/deployments/environments)). `environments.json` is that answer, recorded for the firm; `environments-pilot.json` is the pilot's. The same check can run on a fresh answer whenever the settings change.

**What the check does not see.** It reads one answer, and trusts two settings it cannot follow up. With `custom_branch_policies: true` ("selected branches and tags"), the patterns themselves are in another answer, `GET /repos/acme-law/intake/environments/production/deployment-branch-policies`, whose `branch_policies` each hold a `name` pattern; a pattern of `*` lets every branch in ([REST: deployment branch policies](https://docs.github.com/en/enterprise-cloud@latest/rest/deployments/branch-policies)). Read them before you trust the setting. With `protected_branches: true`, only branches with a protection rule may deploy, but GitHub says that "if no branch protection rules are defined for any branch in the repository, then all branches can deploy" ([deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)). So check that `main` is protected, too. Nor does the answer show whether administrators may bypass the rules; read that in the environment's settings.

**Promotion by digest: build once.** Even with step 1.1's pinned base and hashed packages, a second build of the same commit runs every step again and, unless the build fixes them, writes new timestamps into the image ([Docker: reproducible builds](https://docs.docker.com/build/building/reproducible-builds/)), so it gives an image with another digest: an image nobody has tested. Without those pins it can also pick up other packages. So the pipeline builds once, pushes the image to the registry, and passes on its **digest** (the hash of the image's contents, step 1.1), which `docker/build-push-action` gives as its `digest` output ([build-push-action](https://github.com/docker/build-push-action)). The build job publishes it as a job output, and every deploy job names `${{ needs.build.outputs.digest }}`:

```yaml
build:
  outputs:
    digest: ${{ steps.image.outputs.digest }}
deploy-staging:
  needs: build
  environment: staging
  concurrency:
    group: deploy-staging
    cancel-in-progress: false
    queue: max
  steps:
    - env:
        DIGEST: ${{ needs.build.outputs.digest }}
      run: ./scripts/deploy.sh staging "$DIGEST"
deploy-production:
  needs: [build, deploy-staging]
  environment: production
  concurrency:
    group: deploy-production
    cancel-in-progress: false
    queue: max
  steps:
    - env:
        DIGEST: ${{ needs.build.outputs.digest }}
      run: ./scripts/deploy.sh production "$DIGEST"
```

**What counts as the deploy.** The check knows the firm's deploy only as `deploy.sh`, or an action with deploy in its name. A command deploys when its program is `deploy.sh`, after any `NAME=value` settings and any wrapper such as `sudo`, `env`, `exec`, `command`, `time` or `nohup`. A wrapper's option that takes a value is skipped with its value: in `sudo -u deployer ./deploy.sh …`, `deployer` is the user `sudo` runs it as, not the program. `env -S` is different: its value is the command, so `env -S "./deploy.sh production"` runs `deploy.sh`. Write that value as words with plain spaces between them, unquoted or in double quotes, and with no backslash escapes: GNU env reads single quotes and escapes such as `\_` inside it its own way, and the check does not. The shell's own words before a command on the same line, such as `then`, `do`, `else` and `{`, are skipped too, and `( … )` holds a command of its own. So a job with no recognised deploy, such as one that runs only `cd deploy && ./run.sh "$DIGEST"`, is refused: deploy through `deploy.sh`. A deploy in another form beside a recognised one is not read.

**What the check does not read.** It reads `deploy.sh` only as a simple command: a program and its arguments, after any settings and wrappers, on its own between separators such as `;`, `&&` or a new line. It does not read or check `deploy.sh` inside `bash -c`, `xargs`, a variable, or a command substitution (`$( … )` or backticks, which run a command and put its output in place). A substitution is not parsed, and its closing `)` still cuts the command, so `./scripts/deploy.sh $(echo production) "$DIGEST"` is refused even though bash would deploy the digest; a bare `$(./scripts/deploy.sh production "$DIGEST")` is read as a deploy all the same. Nor does it parse a heredoc (`<<EOF`, then lines handed to a command as its input, up to a line `EOF`): its lines are read as if they were the run's own commands, so `cat <<EOF` with a `./scripts/deploy.sh production "$DIGEST"` line inside passes the check even though nothing runs `deploy.sh`. Call `deploy.sh` directly, outside any substitution or heredoc.

**What counts as reading the digest.** The digest reaches the shell through `env:`, never pasted into the command, as step 2.4 explains for any value a shell reads. Every command that deploys must read it itself, in `deploy.sh`'s own arguments (in `sudo -u "$DIGEST" ./deploy.sh production "$IMAGE"` only `sudo` reads it), or a deploy action take it as an input. The run is read as the shell reads it: a backslash at the end of a line joins it to the next, except inside single quotes, where both stay as text, and except after an escaped backslash (`\\` is one backslash as text, so the new line after it ends the command). A backslash before `;` or `&` keeps it as text, `;` or `&&` inside quotes is left alone, an apostrophe inside double quotes is plain text, and `2>&1` is a redirect, not a second command. A digest echoed by another command or another step, written in a comment, set in `env:` and never read, in single quotes (`'$DIGEST'` is the text, not the value), escaped (`\$DIGEST`), or as `${DIGEST:+other}` (which gives `other`) does not count; `"${DIGEST:?no digest}"` does.

**Tags.** `promotion_problems` refuses any image the deploying steps name by a tag alone, in the command, an input or `env:`, a registry's port included (`localhost:5000/team/intake:latest`): `intake:latest`, `sha256:latest`, or `acme-law/intake:${{ github.sha }}`, since an expression is a tag too. A tag followed by a digest (`acme-law/intake:release@sha256:…`) is pinned by the digest, so it is fine. What the check cannot see is what the script does with the digest it is given: `deploy.sh` itself must deploy that digest, and refuse to run without one.

Each deploy job lists `build` in its own `needs`, even production, which also waits for staging: GitHub's `needs` context "contains outputs from all jobs that are defined as a direct dependency of the current job" ([contexts](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts)), so a job that waits for `build` only through staging reads an empty digest.

`./scripts/deploy.sh` is the firm's own script, which points the service at that digest; Module 5, coming soon ([course plan](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/docs/course-plan.md)), writes what it changes. The registry here is Amazon ECR (Elastic Container Registry), at `000000000000.dkr.ecr.eu-west-2.amazonaws.com`. A tag (`:latest`, or even `:<commit>`) can be pushed again, so a deploy job that names a tag can run an image nobody tested; a digest cannot change. And production waits for staging, so no image reaches production that staging never ran.

**One deploy at a time.** Two pushes to `main` a minute apart start two runs, and without a limit both deploy at once: the older image can finish last and stay in production. A `concurrency` group allows at most one running job in the group; another waits ([control workflow concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)). The firm uses one group per environment, `deploy-staging` and `deploy-production`, shared with step 2.4's rollback, so a rollback during an incident waits for a release instead of racing it. `cancel-in-progress: false` lets a running deploy finish, and `queue: max` keeps waiting deploys in the queue: by default GitHub keeps only one waiting job in a group and cancels the one already waiting, which could be the rollback. (`queue: max` keeps up to 100 waiting, which is far more than the firm ever has.)

**The deploy record.** Each deploy adds a line to the firm's deploy record: the environment, the commit, the digest, the workflow run's id, when it finished (in UTC, Coordinated Universal Time, the same as London's winter time, with its time zone written) and whether it and the checks after it succeeded. `deploys.json` is that record. Before production runs a digest, `promotion_refusal` asks the record whether staging ran that digest and succeeded. A failed staging deploy of the same digest does not count, and neither does a success of any other digest. Step 2.4 uses the same record to roll back.

## Check questions

```question
id: why-not-rebuild
prompt: The pilot built production's image again from the same commit. Why is that not the image that was tested?
options:
  - It is; the same commit gives the same image
  - A second build is a new image, with its own digest and anything that changed since, so only the image staging ran was tested
  - Because production uses a different Dockerfile
answer: A second build is a new image, with its own digest and anything that changed since, so only the image staging ran was tested
explanation: >-
  The digest names the exact bytes. Promoting by digest moves the tested image itself.
```

```question
id: environment-and-oidc
prompt: The production environment has no deployment branch rule. What can a developer's branch do?
options:
  - Nothing; only main can name an environment
  - Name environment production in a workflow, get a token whose subject is the production one, and take the production role
  - Only deploy to staging
answer: Name environment production in a workflow, get a token whose subject is the production one, and take the production role
explanation: >-
  The subject says which environment, not which branch. A rule that allows protected branches only, plus a required
  reviewer, is what makes environment production mean "approved".
```

```question
id: self-review
prompt: Why does the firm turn on prevent self-reviews?
options:
  - So that deployments are faster
  - So that the person who started a deployment cannot also approve it, and a second person always sees what goes to production
  - Because GitHub requires it
answer: So that the person who started a deployment cannot also approve it, and a second person always sees what goes to production
explanation: >-
  A required reviewer who can approve their own deployment is one person deciding alone.
```

```question
id: record-why
prompt: In your own words, why does the deploy record hold the digest as well as the commit?
answer: >-
  The commit says which code; the digest says which image, exactly. Two images can come from one commit, and only the
  digest lets the firm say what ran where, promote the tested one, and roll back to a known image.
explanation: >-
  Step 2.4 chooses a rollback target from this record, by digest.
```

## Hands-on

`main.py` gives you `Deploy` (one entry of the deploy record), `load`, `deploy_record`, `environment_name`, `needs`, `upstream` (step 2.1's), the patterns `BUILT_DIGEST`, `BUILDS` and `BUILD_ACTIONS`, the shell helpers (`commands`, `shell_text`, `program`, `split`, `arguments`, `deploys_with`, `reads_digest`, `deploys` and `uses_digest`), and `show`. The files beside it are the recorded environments (the firm's and the pilot's), the deploy workflows (`deploy.yml` and `deploy-pilot.yml`) and the deploy record `deploys.json`. Write three functions, and read `test_main.py` first:

- `environment_problems(answer)` names what the environments leave open: a missing environment, production with no reviewer, self-review allowed, any branch.
- `promotion_problems(workflow)` names a deploy job that builds, deploys something other than the built digest, or skips build or staging.
- `promotion_refusal(deploys, digest)` says why production may not run a digest yet, or `None`.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/24`): the pilot's set-up fails both checks, the firm's passes, and of the last two images staging ran, one may be promoted and one may not.

## Recap and next

Production now needs a second person, deploys only from protected branches, and runs exactly the image staging ran, by digest, with a record of what went where. **Next:** step 2.4. A release that passed staging can still go wrong in production; the record says what to go back to.
