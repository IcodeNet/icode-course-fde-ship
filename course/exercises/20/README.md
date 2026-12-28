# A workflow that tests and builds

## Concept

Module 1 left an image the firm's IT team accepts, but it is built on an engineer's laptop, by hand, when someone remembers. The firm wants every change tested, built and scanned the same way, by a machine, before anyone may deploy it: a **pipeline**, here a GitHub Actions workflow. A workflow is code that runs with the repository's own token, and soon with a way into the firm's cloud, so it is attacked like code. The pilot's workflow ran other people's actions by names that can be moved, gave its token every right, and ran a stranger's pull request with the repository's secrets in reach. This step reads a workflow as data and refuses those mistakes before the workflow runs.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**A workflow, in four words.** A [workflow](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) is a YAML file in `.github/workflows/`. `on` names the **events** that start it (a push, a pull request). `jobs` are its parts, each run on a fresh machine (a **runner**), and `needs` makes a job wait for others. A job's `runs-on` names the runner's operating system image: `ubuntu-24.04` in this course is the label of GitHub's own runner with Ubuntu Linux 24.04 ([workflow syntax: runs-on](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)), named by its version rather than `ubuntu-latest`, so the pipeline moves to a new Ubuntu release only when someone changes the file. Each job has **steps**: a `run` step is a shell command, and a `uses` step runs an **action**, someone's packaged code, named `owner/repository@ref`. [Course 1's step 6.8](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/67/README.md) wrote a first CI workflow (CI, continuous integration: every change is tested when it is pushed); this step makes it one the firm can trust with a deployment.

The intake service's pipeline, `ci.yml`, has three jobs in a fixed order: **test** (step 1.2's settings, step 1.3's probes and the rest of the tests), **build** (step 1.1's Dockerfile, saved as a file for the next job) and **scan** (Trivy reads the image, and step 1.4's gate decides). Building waits for the tests, and the scan waits for the build, so nothing is built from code that failed its tests, and nothing goes on without a scan.

**Pin every action by its full commit SHA.** An action's ref after `@` can be a tag (`v7`), a branch (`main`) or a commit's SHA (the 40 hexadecimal characters that name one commit). A tag or a branch can be moved to other code by anyone who can push to the action's repository; a full SHA always names the same commit. This is not a theory: in March 2026 attackers holding stolen credentials force-pushed almost every version tag of `aquasecurity/trivy-action` to commits that read the secrets of the runners that used them ([Aqua Security's account](https://www.aquasec.com/blog/trivy-supply-chain-attack-what-you-need-to-know/)). A workflow that named the action by a tag ran the attacker's code on its next run. GitHub's own guidance is to pin each action to a commit SHA ([secure use reference](https://docs.github.com/en/actions/reference/security/secure-use#using-third-party-actions)). The tag goes in a comment, so a reader and a bot such as Renovate can still see which version it is. A short SHA (seven characters) is not enough: only the full one is unique for ever. Two other forms are fine: `./path`, an action in this repository, reviewed with it; and `docker://image@sha256:…`, an image pinned by digest, as step 0.1 taught. A repository can instead keep a **workflow dependency lockfile**, `.github/workflows/actions.lock`, made by the `gh actions-lock` extension, which pins every action, including the actions those actions use; GitHub says SHA pins in the workflow files are then no longer needed, except for calls to reusable workflows (a job's own `uses`), which the lockfile leaves out and which still need a full commit SHA ([workflow dependency lockfiles](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles)). This step checks the pins in the workflow file, which is what a repository without a lockfile relies on.

**Give the token the least it needs.** Every job gets a `GITHUB_TOKEN`, a short-lived token that can act on the repository. `permissions` says what it may do, per scope (`contents`, `packages`, `id-token` and so on), each `read`, `write` or `none`. With no `permissions` key, the token gets the default set in the repository's or the organisation's settings, which the workflow file cannot show. As soon as a workflow names one scope, every scope it does not name is `none`. `write-all` gives every scope write access. The firm's rule:

- at the top, for every job, read only: `permissions: contents: read` (enough to check out the code), or `{}` (nothing), or `read-all`;
- a write permission only on the job that needs it, and only when one of its steps uses an action that needs it. `WRITE_NEEDS` in `main.py` lists them: `id-token: write` lets a job ask GitHub for its OIDC token, which step 2.2 trades for a cloud role; `packages: write` lets it push an image to GitHub's registry; `security-events: write` lets it upload a scan to GitHub's code scanning.

**Never run a stranger's code with the repository's secrets.** A pull request from a fork usually runs on the `pull_request` event, which gets a read-only token and no secrets. The `pull_request_target` event is different: it runs the workflow from the base repository's default branch, with the base repository's token and secrets, so that it can label or comment on pull requests ([securely using pull_request_target](https://docs.github.com/en/enterprise-cloud@latest/actions/reference/security/securely-using-pull_request_target)). If such a job checks out the pull request's own code (`ref: ${{ github.event.pull_request.head.sha }}`, `github.head_ref`, the fork as `repository`, the merge GitHub makes of it with the base, as `refs/pull/<number>/merge` or `${{ github.event.pull_request.merge_commit_sha }}`, `gh pr checkout`, or a fetch of `pull/<number>/head`) and then runs it, a stranger's code runs with the firm's secrets: GitHub calls this a "pwn request". Running includes more than `run: pytest`: installing packages runs their set-up code, and an action can run what it finds. The same names in a `run` step count too: `git fetch origin ${{ github.event.pull_request.head.sha }}`, `git checkout ${{ github.head_ref }}` (also a script injection, since a branch name can hold shell syntax) or a `git clone` of the fork. GitHub accepts a context's parts as `.sha` or `['sha']`, in any case, so the check reads both, and also the runner's own `GITHUB_HEAD_REF` variable. So does a name in `env:` (the step's, the job's or the workflow's) whose value is one of these, read as `$HEAD`, `${HEAD}` or `${{ env.HEAD }}`: step 2.4 teaches passing values through `env:`, and the value is the pull request's code all the same. In a checkout's `ref`, the pull request's number counts too, since a ref built from it, such as `format('refs/pull/{0}/merge', github.event.number)`, can only be a pull request's. In a `run`, the number alone does not: `gh pr comment ${{ github.event.number }}` brings in no code. So the check refuses a `pull_request_target` job with any step after the one that brings in the pull request's code, and a step that brings it in and runs more in the same command (`gh pr checkout 7 && python main.py`, joined by `&&`, `&`, `||`, `;`, a pipe or a new line), wherever that step is. Use `pull_request` instead, or keep the code as data only.

**What the check does not see.** It reads one file, and follows a value only through `env:`: not through a step's outputs (`steps.<id>.outputs`), a shell variable set inside a `run`, or the inputs of actions other than `actions/checkout`. It cannot see the repository's default token permissions, branch protection, secrets the workflow never names, or an action that misbehaves at the SHA you reviewed: pinning makes the code fixed, not safe. Read an action before you pin it, and pin the version you read.

**YAML's `on` is true.** PyYAML follows YAML 1.1, which reads `on`, `off`, `yes` and `no` as booleans, so `yaml.safe_load` returns a workflow's `on:` key as `True`. GitHub reads it as the word `on`. `load_workflow` puts it back, and the first test checks it: a checker that read `workflow["on"]` straight from PyYAML would find no triggers at all, and miss every `pull_request_target`.

## Check questions

```question
id: why-full-sha
prompt: The pilot uses aquasecurity/trivy-action@0.28.0. Why does the check refuse it, when 0.28.0 is a real release?
options:
  - Because old versions have bugs
  - Because a tag can be moved to other code by anyone who can push to the action's repository, while a full commit SHA always names the same commit
  - Because tags are slower to download
answer: Because a tag can be moved to other code by anyone who can push to the action's repository, while a full commit SHA always names the same commit
explanation: >-
  In March 2026 attackers moved almost every version tag of trivy-action to code that read runners' secrets. A
  workflow pinned to the full SHA it had reviewed kept running the reviewed code.
```

```question
id: least-permission
prompt: The scan job holds id-token write, and none of its steps signs in to a cloud. What is wrong?
options:
  - Nothing; id-token write is harmless
  - The job can ask GitHub for an OIDC token that a cloud may trade for a role, which no step of it needs, so a compromised step could use it
  - The scan will fail without it
answer: The job can ask GitHub for an OIDC token that a cloud may trade for a role, which no step of it needs, so a compromised step could use it
explanation: >-
  A permission is a capability for every step of the job, including third-party actions. Grant it only to the job
  whose step signs in.
```

```question
id: pwn-request
prompt: Which job does the check refuse?
options:
  - "on: pull_request, checks out the pull request's head and runs pytest"
  - "on: pull_request_target, checks out the pull request's head and runs pytest"
  - "on: pull_request_target, only adds a label, with no checkout"
answer: "on: pull_request_target, checks out the pull request's head and runs pytest"
explanation: >-
  pull_request_target runs with the base repository's token and secrets. Running the pull request's own code there
  hands them to whoever opened it. On pull_request, a fork's code gets a read-only token and no secrets.
```

```question
id: yaml-on
prompt: In your own words, why does load_workflow move the True key back to "on"?
answer: >-
  PyYAML reads the word on as the boolean true, so the triggers would sit under True and a check for
  pull_request_target would find nothing. GitHub reads it as the word on, so the checker must too.
explanation: >-
  A checker that reads the file differently from the system that runs it checks a different file.
```

## Hands-on

`main.py` gives you `load_workflow`, `triggers`, `needs` and `action`, the patterns `FULL_SHA` and `DIGEST`, `WRITE_NEEDS`, `ORDER`, `fetches_pr_code` and `workflow_problems`, which runs every check. `ci.yml` is the firm's pipeline and `ci-pilot.yml` the pilot's. Write five functions, and read `test_main.py` first:

- `upstream(workflow, job)` is every job a job waits for, directly or through others.
- `pin_problems(workflow)` names each action or reusable workflow not pinned by a full commit SHA (or a digest, for `docker://`).
- `permission_problems(workflow)` names write access that no job needs.
- `pull_request_target_problems(workflow)` names each `pull_request_target` job that runs the pull request's own code.
- `order_problems(workflow)` checks that build waits for test and scan waits for build.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/20`): the pilot's workflow has eleven problems, and the firm's none.

**If you want a second opinion (optional).** [zizmor](https://docs.zizmor.sh/) is a static analysis tool for GitHub Actions and other CI/CD set-ups: install it as its documentation says, run it on `ci-pilot.yml` and compare what it finds with this step's list. No test needs it.

## Recap and next

You can read a workflow as data and refuse moved tags, a token with more rights than its jobs need, a stranger's code run with the firm's secrets, and jobs that skip the tests or the scan. **Next:** step 2.2. The pipeline builds and scans; to deploy, it must reach the firm's cloud without a key stored in GitHub.
