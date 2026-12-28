# Course plan: Ship it in the customer's environment

Course 7 of the forward deployed AI engineer track, in [Icode Workshop](https://github.com/IcodeNet/Icode-workshop). It follows the shape of the worked examples in [AGENTS.md](../AGENTS.md#plan-a-course-from-these-examples) and the plans of its written siblings, [course 3, MCP servers and agent skills for customer systems](https://github.com/IcodeNet/icode-course-fde-agents/blob/main/docs/course-plan.md) and [course 5, Eval gates and production monitoring](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/docs/course-plan.md). Modules 0 to 4 are written; Modules 5 to 7 follow, one PR each.

Every example follows Acme Law, an invented firm of solicitors with offices in the English Midlands, and its client intake assistant. Every client, enquiry, name, key, password, host, account number and price is made up.

## Problem

A pilot of an AI system works on the engineer's laptop: a key in a `.env` file, a container that runs as root from `python:latest`, a port open to anyone, and a model called in whichever region was the default. The customer, a law firm, says yes, and asks for it in **their** environment: their cloud account in a UK region, sign-in with their staff accounts, nothing reachable from the internet, client data kept in the UK, a record of who opened which enquiry, a bill nobody is surprised by, and a team of their own who can run it. Most pilots stall here, because nobody on the build side knows the steps between "it works" and "the customer runs it".

## Goal

Ship an AI service in the customer's environment, in Python: a container image the customer's IT team accepts; CI/CD in GitHub Actions that tests, builds, scans and deploys every change, and signs in to the cloud with OIDC instead of a stored key; secrets in a secret store, rotated without downtime and kept out of logs; sign-in through the customer's identity provider with OAuth 2.0 and OpenID Connect, with roles and an audit log; network limits and data residency written as Terraform and checked before anything is created; cost alerts as code; and a handover with a runbook the customer's team has tried. Every test runs offline on files and recorded replies, at no cost; AWS and Azure appear through recorded responses and optional local emulators. The capstone is the first version of the acme-law client intake assistant.

## Main terms

| Term | The question it answers |
|---|---|
| Container image, Dockerfile and registry | What exactly do we ship, how is it built, and where is it kept? |
| CI/CD and a pipeline | How is every change tested, built and released, the same way each time? |
| Environment and promotion | Which copy of the service is this (development, staging, production), and how does a tested image move to the next? |
| Secret, secret store and rotation | Where do keys live, who may read them, and how do we change one without stopping the service? |
| OAuth 2.0, OpenID Connect (OIDC) and a token | What may this caller do (OAuth's access token), and who is this person (OIDC's ID token)? |
| Identity provider and federation | Who issues the tokens, and how does a pipeline prove who it is to a cloud without a stored key? |
| 401 and 403 | Did the caller fail to sign in (401 Unauthorized), or sign in and lack the right (403 Forbidden)? |
| Network limits (private networks, firewall rules, egress allow-list) | Who can reach the service, and what can the service reach? |
| Data residency and region | Where is client data stored and processed? |
| Infrastructure as code and a Terraform plan | What will be created, where, before anything is? |
| Audit log | Who saw or changed what, and when, in a record nobody can quietly change? |
| Budget and cost alert | Who hears about the bill before it is spent? |
| Runbook and handover | Can the customer's team run it without us? |

How they differ: an image is what ships, the pipeline is how; a secret reaches a system, a token proves a caller; OAuth says what a caller may do, OIDC who a person is, and federation lets a pipeline prove who it is with no stored key; a 401 means "sign in", a 403 means "not allowed"; network limits decide who can reach the service, sign-in who may use it; residency is where data is, the audit log who touched it; a plan says what will exist, before it does; a cost alert watches money, a runbook everything else.

## Before

Course 1 of the track, or the same skills; the rest of the track helps and is not required. This course links them step by step instead of teaching them again:

| From | Used here for |
|---|---|
| Course 1, [2.3 settings and secrets from the environment](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/24/README.md) | Module 1's start-up checks and Module 3's secret store build on pydantic-settings |
| Course 1, [5.1 a FastAPI service](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/50/README.md), [5.2 dependencies and an API-key check](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/52/README.md), [5.4 testing in memory](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/56/README.md), [5.5 logs and health checks](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/58/README.md) | The intake service; Module 4 replaces the API key with tokens; Module 1 turns the health checks into a container's |
| Course 1, [6.8 a pre-flight check, a CI workflow and a handover note](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/67/README.md) | Module 2 builds the deployment pipeline on that workflow; Module 6 turns the note into a runbook |
| [Course 2, Calling frontier models in production](https://github.com/IcodeNet/icode-course-fde-models): recorded replies, structured output, one log line per call | The capstone's extraction step, and the model provider as an outside host in Module 5 |
| [Course 3, MCP servers and agent skills for customer systems](https://github.com/IcodeNet/icode-course-fde-agents): scopes and access tokens | Module 4's roles use the same least-privilege idea, for people |
| [Course 5, Eval gates and production monitoring](https://github.com/IcodeNet/icode-course-fde-evals): the gate in CI, tracing and alerts | Module 2 runs the eval gate as a job; Module 6's cost alerts sit beside course 5's quality alerts |
| [Course 6, Data pipelines for AI](https://github.com/IcodeNet/icode-course-fde-data) | The course before this one on the track; Module 5's retention rules apply to the data it moves |
| [Azure AI Search for Apps and Agents](https://github.com/IcodeNet/senior-ai-engineer-labs) | Cloud design on Azure, in more depth than Module 5 |

## How it runs: £0, offline by default

- **No test needs Docker, a cloud account or the network.** Dockerfiles, workflows, Compose files and Terraform plans are read as text or JSON. The repository's own tests run behind a guard (`tests/conftest.py`) that fails any connection to another computer.
- **Clouds are played by recorded responses.** A Terraform plan is the JSON that `terraform show -json` prints, recorded once against a local emulator and checked into the step. An AWS or Azure API answer is a recorded file in the shape the service sends, with invented ids (`acme-law-…`, account `000000000000`, the account id LocalStack uses).
- **Local emulators are optional.** [LocalStack](https://docs.localstack.cloud/) for AWS and [Azurite](https://learn.microsoft.com/en-us/azure/storage/common/storage-use-azurite) for Azure storage run in Docker on the learner's computer, for a learner who wants to run a command for real. No test needs them. Where a cloud service has no free local emulator in the course, the step uses AWS, played by moto or LocalStack, and shows the Azure command as text, as Module 3 does for Key Vault.
- **Sign-in is played by a local identity provider.** Tokens in tests are signed in the test with a key made in the test, and checked against a JSON Web Key Set (JWKS, the public keys an identity provider publishes) served from memory. No test reaches Microsoft Entra ID or any other provider.
- **A real cloud is paid-optional.** A step that offers a real AWS or Azure account declares `cost` with `"kind": "paid-optional"`, says what is created, what it costs and how to delete it, and its tests still pass without it.
- **A real model is optional.** The capstone's extraction runs on recorded replies; Ollama (`npm run local-model`) is the free way to try a real model.
- **CI never reaches a cloud, a registry or a provider.**

## Lessons

Folder IDs follow the track's rule: Module M owns `M0`–`M9`, recap at `M9`; learners see M.N. Every step has a failing starter (`Not implemented: <name>`, listed in `LEARNER_FUNCTIONS` in `tests/test_steps.py`), the same `test_main.py` in `problem/` and `solution/`, and planted bugs in `tests/test_planted_bugs.py`. The libraries named are the ones a module adds; versions are pinned when the module is written.

Every module serves the same portfolio item, **[Law firms 1, the client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant)**: each builds one part of what the capstone assembles. The **edition** column names the Forward Deployed newsletter edition that a module can be linked from, once it is live and reviewed by that edition's "needed by" date.

| Module | Edition it serves | Portfolio part |
|---|---|---|
| 0 Start here | 8, "Pilot to production" (Tue 26 Jan 2027, needed by Sun 24 Jan): why a pilot is not production | The review of the pilot |
| 1 A container the customer can run | 8: deploying | The image and its health checks |
| 2 CI/CD with GitHub Actions | 8: deploying | The pipeline and its OIDC sign-in to the cloud |
| 3 Secrets and configuration | 8: securing | Secrets in a store, rotation, redacted logs |
| 4 Sign-in with OAuth and OIDC | 8: securing; 7, "Enterprise retrieval" (who may see what), as further reading | Sign-in, roles and the audit log |
| 5 Network limits and data residency | 8: further reading on securing (the edition links Modules 1 to 4) | UK regions, a private network, retention |
| 6 Cost alerts and handover | 10, "Handover and hiring" (Tue 2 Feb 2027), as further reading beside course 8 | Budgets, the runbook and the restore drill |
| 7 Capstone | 8 and 10 | The intake assistant, deployed and handed over |

Edition 8 links the deploy-and-secure part of this course: Module 0 for the gap between a pilot and production, and Modules 1 to 4 once they are live. Each linked module's lesson gets a "Read alongside" line naming the edition, so the link works both ways.

### Module 0 · Start here (written)

| Step | ID | Title | The learner builds | Planted bugs the tests catch |
|---|---|---|---|---|
| 0.1 | `01` | Start here: the goal, the terms and the path | Reads the three opening paragraphs, the main terms and the track. Writes `instructions` (a Dockerfile read as Docker reads it: comments, continued lines, keywords in any case), `is_pinned` (a tag other than `latest` in any case, or a well-formed `sha256` digest; a registry's port and an empty tag are not tags; the lesson explains that a tag selects a series and only a digest pins the exact image, as production does), `excludes_env` (the last matching `.dockerignore` line decides) and `dockerfile_problems`: an unpinned base image, a secret in `ENV` or `ARG`, `COPY .` with `.env` let in, a service on `127.0.0.1`, uvicorn with no `--host` (its default is `127.0.0.1`), and no user that is not root in the final stage, with a stage's user inherited from the stage it is built from (an image's own user cannot be seen, so a `USER` is asked for) | Lines counted from 0; a comment inside a continued instruction kept; every line its own instruction; the keyword's case kept; a tab not ending the keyword; `latest`, `LATEST` or an empty tag counted as a version; any text after `@` counted as a digest; a registry's port read as a tag; a digest ignored; an earlier stage, a stage in another case, `scratch` or a `--platform` flag reported as an unpinned image; a secret `ARG` missed; `COPY .` reported when `.env` is kept out; `ADD .` or `./` missed; the destination read as a source; the first `.dockerignore` line deciding; a `!` line read as an exclusion; a leading `/` kept; `localhost` missed; the first `--host` deciding; uvicorn with no `--host` missed, or reported when a host is named; a stage built from an image inheriting an earlier stage's `USER`; a stage built from an earlier stage starting as root, or a stage's user never recorded; the first `USER` deciding; `0:0` or `0` not read as root |
| 0.2 | `02` | The pilot's secrets | The problem in one exercise: the pilot's repository (`pilot.json`) has shared four secrets four ways. `is_placeholder` (empty, `<…>`, or a `${…}` reference), `find_secrets` (a committed `.env` file, an AWS access key ID (the public half of a long-lived key), a password inside a URL, a literal value for a secret setting in `.env`, YAML, Compose lists and typed Python fields, without inline comments, never code that reads one; the lesson names what a one-line scan cannot see) and `review` (each finding by path and line, what to change first and what to remove after, never the secret) | `$NAME` read as a reference; a reference read as a secret; `<` alone a placeholder; quotes or the spaces inside them kept; the whole path compared for `.env`; `.env.example`, `.env.sample` or `.env.template` reported; `.env.production` missed; an inline comment read as part of the value; an unquoted word in Python read as a literal; a placeholder password in a URL reported; only the first password on a line checked; a secret word anywhere in a name; a lower-case name missed; a trailing comma read as part of the value, or kept when spaces follow it; code that reads a secret reported; a quoted value with spaces missed; files in the order given; the `.env` finding telling the firm to delete the file before changing its values; the review repeating the line; the setting's name left out |
| 0.3 | `09` | Recap: what we learned | | |

### Module 1 · A container the customer can run (written)

Step 0.1 lists what is wrong with the pilot's Dockerfile. This module writes the one the firm's IT team accepts, and makes the service behave the way a container platform expects. Libraries added: pydantic-settings, fastapi and httpx at course 1's pins, and pyyaml; the doctor imports each.

| Step | ID | Title | The learner builds | Planted bugs the tests catch |
|---|---|---|---|---|
| 1.1 | `10` | An image the IT team accepts | `render_dockerfile`: two stages, both pinned by digest, the runtime packages (a given `requirements.in`, locked with hashes by `uv pip compile`) installed with `--require-hashes` in the build stage only, the base image's own pip removed from the final stage, a numbered user created before the files, code owned by root, uvicorn on `0.0.0.0`; checked by step 0.1's review, given as `review.py` (and kept equal to step 0.1's solution by `tests/test_steps.py`). `render_dockerignore`: the course's lines first, extras once, and never an extra `!` line that lets a .env file back in. `image_problems`: a recorded `docker image inspect` read for size (in millions of bytes, rounded up), user, secret settings (by name, or by a password in a URL) and the exposed port | pip and the lock file left in the final stage; the base image's pip left in; an extra line letting .env back in, or checked before its spaces are taken off; a digest with text around it accepted; a size over the budget shown at the budget; the digest dropped; the user created after the files; the code owned by the service's user; uvicorn on `127.0.0.1`; an extra `.dockerignore` line before the rules, or twice; the budget in mebibytes; root with a group not read as root; a secret setting named with its value; a password in a URL in the image's environment missed |
| 1.2 | `12` | Settings checked at start-up | `setting_errors` (one line per validation error, by variable name, never the value), `rule_problems` (UK regions in staging and production; no `*` origin, https origins and no debug logs in production; an https model host outside development) and `startup` (refuses with every reason: a list that is not JSON, validation errors, broken rules) over a given pydantic-settings `Settings` with `hide_input_in_errors`, raised `from None` so pydantic's error is not printed with the refusal; UK regions framed as Acme Law's own requirement | the rejected value printed; a refused region or origin repeated; the field's name instead of the variable; staging not held to UK regions; any origin, debug logs or a plain http model host allowed; only the first broken rule reported; the service started with broken rules; a list that is not JSON not caught; pydantic's error chained to the refusal; rejected values shown in pydantic's own errors |
| 1.3 | `14` | Health, readiness and a clean stop | `readiness` (every check at once with a time limit: ok, failed or timed out, a check's own TimeoutError being a failure), `drain` (marks draining, keeps serving for a settle time even when idle, then waits for the work in flight up to one fixed deadline, looking at `in_flight` again after every wake, and returns what it dropped) and `make_app` (`/healthz` always alive; `/readyz` 200 or 503 with each check, 503 while draining, looked at again after its checks; `POST /drain` for a Kubernetes `exec` preStop hook, from this computer only, with an optional drain token that must match exactly and may not be empty; every other request served and counted, draining or not). The lesson teaches the order of a clean stop on Kubernetes (the drain before uvicorn's own shutdown), ECS's deregistration before SIGTERM, uvicorn 0.58.0's `--timeout-lame-duck` on Azure Container Apps as a separate mechanism, why `--forwarded-allow-ips='*'` would open the drain route, and a grace period that covers it all; tested in memory through httpx's ASGI transport | readiness that never runs its checks; a check that raises breaking readiness; checks with no time limit, or one after another; health failing while draining; readiness still ready while draining, or not looked at again after its checks; new work refused while draining; anyone allowed to start a drain; the drain route answering before the drain is over; a check's own TimeoutError read as timed out; a request that raises staying counted; a stop that waits only for the first request, returns before the work finishes or on its first wake, ends at once when idle, lets its settle time outlast the deadline, or never marks the service as draining; a deadline that starts after the settle time; the drain route ignoring the app's settle time; the drain token not checked, passed with no header, passed as a prefix, or accepted when empty |
| 1.4 | `16` | What is inside the image | `flaws` (a recorded, invented Trivy JSON report read into flaws), `waiver_problems` (an owner and an end date), `gate` (CRITICAL or HIGH with a fix blocks, unless a valid waiver covers that flaw in that package), `watch_list` (serious flaws with no fix yet) and `licences_to_review` (a CycloneDX SBOM against the SPDX licences the firm agreed; a simple `OR` expression is a choice, and one with `AND`, `WITH` or brackets goes to review) | a flaw with no fix blocking; a medium flaw blocking; a waiver with no end date, an expired one or one with no owner accepted; a waiver ending today read as ended; a waiver covering its flaw in every package; an `OR` expression needing every choice; an expression with `AND` or brackets accepted; a licence's name read as its id; a flaw found at two versions watched twice |
| 1.5 | `18` | A local stack to run it with | `published_host`, `port_problems`, `environment_problems` and `compose_problems` over a Compose stack (the intake service, PostgreSQL and LocalStack) read with pyyaml: loopback-only ports in the short and the long form, secrets only by reference (a default such as `${X:-value}` counts as written, and so does a password in a URL, whatever the setting is called), pinned images, dependencies waited for with `service_healthy` and a healthcheck that runs, and one-shot jobs with `service_completed_successfully` | a port with no host read as safe; the long form's `host_ip` ignored; IPv6's loopback not counted; a reference read as a written secret; the list form of `depends_on` read as waiting for health; a default read as a reference; a password in a URL missed, counted when it is a reference, or missed in a value's second URL; a query or fragment read as a user name and password; a reference's `?` in a URL's user name read as the URL's end, so the password after it is missed; a dependency with no healthcheck, or a disabled one, accepted; a one-shot job told to wait for health; `latest` accepted; a registry's port read as a tag |
| 1.6 | `19` | Recap: what we learned | | |

### Module 2 · CI/CD with GitHub Actions (written)

Module 1 builds an image on a laptop. This module builds it in a pipeline on every change, and deploys it without a stored cloud key. Libraries added: pyjwt 2.15.1 and cryptography 51.0.1 (course 3's pins), for tokens signed and checked in step 2.2's tests; the doctor imports each.

| Step | ID | Title | The learner builds | Planted bugs the tests catch |
|---|---|---|---|---|
| 2.1 | `20` | A workflow that tests and builds | Over a workflow read with pyyaml (the given loader puts YAML 1.1's `on: True` back under `on`): `upstream` (every job a job waits for, through others, ending on a loop), `pin_problems` (every action and reusable workflow pinned by a full lower-case commit SHA after its last `@`, a `docker://` action by digest, `./` local; the lesson names the March 2026 trivy-action tag compromise and workflow dependency lockfiles), `permission_problems` (permissions set at the top and read-only there; a job's write only when one of its steps uses an action in `WRITE_NEEDS`), `pull_request_target_problems` (a `pull_request_target` job that brings in the pull request's own code by checkout `ref` or `repository` (its head, its branch or its merge commit, written with `.x` or `['x']`, or a `pull/<number>` ref; its number, as `format()` uses it; or a name in `env` that holds one of these), or by a `run` that names its head, branch or fork, runs `gh pr checkout` or fetches `pull/<number>`, and has any step after it or runs more in the same command; action names compared in lower case) and `order_problems` (build waits for test, scan for build, directly or not) | a tag accepted as a pin; a short SHA accepted; `write-all` for every job accepted; a write no step needs accepted; a `pull_request_target` job that runs the pull request's code passing; `github.head_ref` not read as the pull request's code; a checkout of the merge ref or the merge commit not read as its code; a fetch of `pull/<number>` without `refs/` missed; a head expression in a `run` missed; bracket indexing missed; a number in a checkout ref missed; a head through `env` missed; a lone `&` not read as a join; fetch and run in one command missed; an action's name compared with its case; waiting through another job reported; a loop of needs counting the job itself |
| 2.2 | `22` | Signing in to the cloud with OIDC | Tokens signed in the tests with an RSA key made there, read by a given `read_token` against a JWKS in memory (RS256, issuer, times; the audience left to the role). `string_like` (IAM's `StringLike`: `*`, `?`, whole value, case counted), `condition_holds` (every operator and key, any listed value, a missing or non-text claim and any unknown operator never holding), `trusts` (an applying Allow and no Deny that may apply: a Deny it cannot read refuses the token), `policy_problems` (the audience exactly `sts.amazonaws.com`; a `sub` present, with no `StringLike` wildcard and among the role's subjects) and `credential_matches` (Azure's exact issuer, subject and audience). The lesson covers the `sub` forms, GitHub's numeric-id subjects for repositories created after 15 July 2026, IAM's refusal of a wildcard-only `sub`, Azure's 20 standard credentials with no wildcards, and Entra ID's flexible credentials (in preview), whose wildcards can make one too wide | a subject matched as a prefix; `StringLike` ignoring case; the audience not asked for; `?` not read as a wildcard; a Deny that does not win; a Deny the check cannot read dropped; an unknown operator allowed; Azure's audience not checked; Azure's subject matched as a prefix |
| 2.3 | `24` | Environments, approvals and promotion | `environment_problems` over GitHub's recorded REST answer for the environments (staging and production present; production with a required reviewer, prevent self-review, and protected or selected branches only; the lesson says required reviewers need GitHub Enterprise in a private repository, and names what the check cannot see: custom branch patterns, and protected branches only with no branch protected), and a `concurrency` group per environment, shared with the rollback, `promotion_problems` over the deploy workflow (no deploy job builds; a job deploys only through `deploy.sh` (after settings and wrappers such as `sudo`) or a deploy action, and every command that deploys reads `${{ needs.build.outputs.digest }}` itself, as the shell reads the `run`, or a deploy action takes it as an input; a job that deploys another way is refused; no image named by a tag alone, an expression included, in a deploying step's command, inputs or `env` (a tag pinned by `@digest` is fine); each that reads the digest needs `build` directly; each waits for build; production waits for every staging job) and `promotion_refusal` over the deploy record (a digest reaches production only after a successful staging deploy of it) | production built again from the branch passing; a deploy by tag passing; a digest read through `env` missed by the direct-needs check; a job that waits for build through another reading its output; a digest set in `env` and never read; a digest echoed by another step or command, in a comment or in single quotes; only one of two deploy commands checked; a backslash continuation, an escaped or quoted `;`, an apostrophe in double quotes, `2>&1`, a `NAME=value` prefix, a wrapper such as `sudo`, `${DIGEST:?…}` or `${DIGEST:+…}` misread; any command that reads the digest counted when no step deploys; `sha256:latest` not read as a tag; a registry's port hiding a tag; a bare digest read as a tag; a tag in a deploy command, as an expression or through `env`; a tag pinned by a digest refused; production not waiting for staging; self-review not checked; a reviewer rule with nobody in it counting; a failed staging deploy letting the digest through; a production deploy counting as proof from staging |
| 2.4 | `26` | Rolling back | From the deploy record, ordered by time: `running` (the latest deploy, whatever its status), `last_good` (the latest succeeded deploy in the same environment, of another digest) and `rollback_command` (`gh workflow run rollback.yml` with the environment and digest, or a plain error that says to fix forward); the given `rollback.yml` runs the same deploy as the same environment, with typed inputs passed through environment variables; ties in time broken by `run_id`; the command passes the running digest as `from`, which the workflow checks again inside the concurrency lock with the target; the lesson names what a rollback cannot undo (database changes) | a rollback to a release that failed its checks; the record read in the file's order; the running image as its own target; an image proved only in staging as production's target; ties kept in the file's order; the running digest left out of the command |
| 2.5 | `28` | The eval gate as a job | Course 5's gate as the job `eval-gate` (linked, not taught again): `gate_problems` (every deploy job waits for it, no `always()`, `!cancelled()`, `failure()` or `cancelled()` in a deploy's `if:`, no `continue-on-error` other than false, an expression included, on the gate or any of its steps, a step whose whole command runs `gate_exit.py` in the foreground with no `if:`, and any status function other than a plain `success()` refused, negated or compared included; an `if:` normalised, so `!(success())` and `success() == false` are `!success()`), `simulate` (a run played by GitHub's rules for `needs` and those status checks, for the forms the course uses) and `deploy_refusal` (only a `pass` report for the commit being deployed; no report, another commit or an inconclusive result never deploys) | a deploy not waiting for the gate passing; `always()` on a deploy passing; `continue-on-error` on the gate passing, or refused only as the literal true; `continue-on-error` on a step of the gate passing, or refused only as the literal true; an inconclusive result deploying; a report for another commit counting; `!cancelled()` read as `cancelled()`; `!success()` not refused, or simulated as `success()`; `!failure()` simulated as `failure()`; `!(success())` or `success() == false` not read as `!success()`; a gate run in the background, on two lines, or as a redirect to a file, counted; spaces kept in the simulator; a gate step ending in `\|\| true` or under an `if:` counted; only direct needs deciding whether a job runs |
| 2.6 | `29` | Recap: what we learned | | |

### Module 3 · Secrets and configuration (written)

Step 0.2 found the pilot's secrets, and Module 2 removed the cloud key. This module keeps the service's own secrets in a store and out of every log. Libraries added: boto3 1.45.8 and moto 5.2.7 (the latest on PyPI when the module was written), for Secrets Manager played in memory; the doctor imports each. Azure Key Vault is shown as `az` commands only: this course plays AWS in its tests.

| Step | ID | Title | The learner builds | Planted bugs the tests catch |
|---|---|---|---|---|
| 3.1 | `30` | A secret store, read at start-up | Over Secrets Manager played by moto (account `000000000000`, AWS's documentation example key pair): `fetch` (the `AWSCURRENT` version by name, with its version id; a missing secret, an empty one or any refusal raised by name and error code, never chained, never an empty string), `cached` (served while younger than its time to live, read again at it, never served stale when the store fails), `load_secrets` (every secret at start-up, or every reason at once) and `child_environment` (no secret setting, no `AWS_` setting such as the task role's credential address, no password in a URL) | a secret cached for ever; a stale secret served when the store fails; an unreachable store not turned into a missing secret; a missing secret turned into an empty string; the store's error chained; start-up stopping at the first missing secret; an expired secret not read again; a child keeping the AWS settings; a child keeping a password in a URL |
| 3.2 | `32` | Rotation without downtime | AWS's four rotation steps on moto: `start_rotation` (createSecret: one `AWSPENDING` version however often it runs), `finish_rotation` (finishSecret: `AWSCURRENT` moved, `AWSPENDING` left alone, as AWS asks) and `revoke_refusal` (not before one cache lifetime after the switch, nor while the provider still sees the old key used after it); a given in-memory provider and service copies play a whole rotation with no failed request; the lesson covers single-user and alternating-users rotation | the old key revoked at the switch; a second pending version from a second run; a retry asking the provider for another key; `AWSPENDING` removed with a separate call; a late use of the old key ignored |
| 3.3 | `34` | Nothing secret in a log | `uk_phone` (a normal form: digits only, `+44` as `0`, 10 or 11 digits with one leading 0), `phones` (inside a match that is too long, the longest run of whole parts from a part that can start a UK number, so a number beside a time, a count or another number is still found), `redact` (the service's secrets by value, as written and URL-quoted, longest first; email addresses; UK phone numbers; client names in any case and spacing as whole words) and `scrub` (a log record's message with its arguments, its whole traceback kept as `exc_text` with `exc_info` cleared, and its stack); phone numbers from Ofcom's drama ranges | a secret inside an exception's message written; a phone number with spaces missed; a URL-quoted secret missed; a name in another case missed; the message's arguments left for the formatter; the stack not redacted; a number beside other figures left whole; arguments that do not fit failing the request |
| 3.4 | `36` | Secret scanning in CI | Step 0.2's scan, given as `scan.py` and kept equal to step 0.2's solution by `tests/test_steps.py`, over a recorded pull request: `commits_in` (what `git rev-list --reverse base..head` printed), `scan_commits` (every commit, each finding once by a fingerprint that does not write the secret down), `allowlist_problems` (an owner, a reason, a test folder) and `gate`; a CI job with `fetch-depth: 0` and a pre-commit hook kept in `.githooks/`, to read | only the last commit scanned; a SHA with text after it read as a commit; an allow-list entry with no owner still covering a finding; an allowed value outside the test folders; a finding reported again in every later commit |
| 3.5 | `39` | Recap: what we learned | | |

### Module 4 · Sign-in with OAuth and OIDC (written)

The service still trusts whoever reaches it. This module makes every request prove who is asking, and records what they saw. No library is added: pyjwt, cryptography, fastapi and httpx are already pinned. Every token is signed in the tests with a key made there; every identity provider is played in memory.

| Step | ID | Title | The learner builds | Planted bugs the tests catch |
|---|---|---|---|---|
| 4.1 | `40` | Checking a token | Course 3's step 2.2 claim checks are linked, not taught again. `find_key` (the JWKS key by its exact `kid`, RSA, `use` `sig`, `alg` RS256; no `kid` finds nothing), `signing_key` (Microsoft's signing key rollover advice: fetch at first use and hourly, again at once for an unknown `kid` but never more than every 5 minutes, the last good key set kept while the provider is down, never one older than 24 hours), `check_token` (PyJWT with the key, RS256 only, issuer, audience, 30 seconds of leeway, required claims; the reason names PyJWT's error, never the token), `bearer_token` (the scheme in any case; another scheme is no token) and `challenge` (RFC 6750's `WWW-Authenticate`: no error code without a token, `invalid_token` for a bad one, never why); a given FastAPI app answers 401 | the `none` algorithm accepted; the audience not checked; another issuer let in; no leeway; the first key used whatever the `kid`; a token with no `kid` finding a key with none; an encryption key or another algorithm's key used; an unknown `kid` fetching on every request; a rotated key never fetched; a key set older than a day trusted; the hourly refresh skipped; a lower-case `bearer` refused; an error code on a 401 with no token |
| 4.2 | `42` | Roles and 403 | `roles` (the firm's Entra ID groups by object id to intake officer, fee-earner, supervisor and IT admin; no `groups` claim means no roles; a groups overage, `_claim_names`, refused rather than guessed), `allowed` (one matching role; a route with none open to nobody), `decision` (401 without a valid token, 403 for a signed-in caller without the role or for an overage, a route not in the table open to nobody) and `table_problems` (an empty route, a role no group gives, IT on client data) | a missing role read as every role; 401 returned where 403 is right; a bad token's 401 with no `invalid_token`; a route with no role open to all; an overage read as no groups; IT on client data not named |
| 4.3 | `44` | The browser's sign-in | Against `FakeIdentityProvider` in memory: `pkce_pair` (RFC 7636's verifier and S256 challenge from 32 to 96 random bytes, checked against the RFC's own example), `start_sign_in` (state, nonce, browser id and verifier from fresh randomness; the verifier stays on the server), `finish_sign_in` (the state used once whatever follows, bound to the browser that started, 10 minutes at most, the provider's error checked after the state and shown only as one of RFC 6749's codes, the code redeemed with the verifier, the ID token's nonce required); the lesson says a confidential app also authenticates at the token endpoint, as step 4.4 does and `session_cookie` (`__Host-`, `Secure`, `HttpOnly`, `SameSite=Lax`, 8 hours) | the state not checked; a state and its verifier used again; the browser not checked; an old sign-in accepted; the nonce not checked; `plain` sent as the method; the verifier's padding kept; the cookie readable by scripts; the provider's description shown; an error code shown as it arrives; the error read before the state; an ID token with no nonce accepted; a verifier longer than 128 characters |
| 4.4 | `46` | One service calling another | `token_request` (client credentials with a platform assertion and no secret, scope `api://acme-law-cms/.default`), `service_token` (one token per audience, renewed 5 minutes before it expires, `expires_in` as a number or text, and refused unless finite and above 0, nothing cached on a refusal) and `cms_headers` (only `x-request-id` and `accept-language` forwarded, then the service's own token); the lesson names the on-behalf-of flow for when the other system must know the person | a person's token passed on to another service; one token for every audience; a token kept until it expires; an `expires_in` of inf, nan or below 0 cached; the bare audience as the scope |
| 4.5 | `48` | An audit log nobody can quietly change | `entry_hash` (SHA-256 of canonical JSON with `prev`), `record` (who, what, when in UTC, the enquiry's number and the names of changed fields only; a time with no zone refused) and `verify` (an edit, a removal, an addition, a move or a first entry not from `GENESIS` found; entries cut from the end found against an anchor kept in immutable storage) | an entry edited in place passing; a removed entry passing; the next link checked against a hash worked out again; the anchor not checked; the changed values written into the log; a time with no zone accepted; the first entry not checked against `GENESIS` |
| 4.6 | `49` | Recap: what we learned | | |

### Module 5 · Network limits and data residency

Sign-in decides who may use the service. This module decides who can reach it, what it can reach, and where its data lives, before anything is created.

| Step | ID | Title | The learner builds | Libraries | Planted bugs |
|---|---|---|---|---|---|
| 5.1 | `50` | Reading a Terraform plan | Terraform basics: resources, variables and a plan; a recorded `terraform show -json` plan read into the resources it creates, changes and destroys, and a check that refuses a plan that destroys a database | (none: `json`) | A replace (destroy then create) read as an update |
| 5.2 | `52` | Keeping data in the UK | Every resource's region checked against the firm's list (`uksouth`, `ukwest`, `eu-west-2`), including backups, logs and the model endpoint, and global services named for a decision | (none) | A backup copy in another region passes; a resource with no region of its own passes |
| 5.3 | `54` | A private network | No public address on the service or the database, no inbound rule open to `0.0.0.0/0` (every address), storage reachable only from the private network, and the firm's offices and VPN as the only way in | (none: `ipaddress`) | `0.0.0.0/0` written as `::/0` missed; a rule to one port read as a rule to all |
| 5.4 | `56` | What the service may reach | An egress allow-list: the database, the secret store and the model provider's UK host, by name; a check of the plan's outbound rules and of the service's own outbound calls | (none) | A wildcard host allowed |
| 5.5 | `58` | Encryption and keeping data only as long as needed | Encryption at rest with the firm's own key where the policy asks; a retention rule that deletes enquiries the firm did not take on after its policy's number of days, and keeps the audit log | (none) | The audit log deleted with the enquiries; days counted in the wrong time zone |
| 5.6 | `59` | Recap: what we learned | | | |

### Module 6 · Cost alerts and handover

The service is deployed, secured and in the UK. This module makes sure the bill and the running of it are the customer's, not a surprise and not ours.

| Step | ID | Title | The learner builds | Libraries | Planted bugs |
|---|---|---|---|---|---|
| 6.1 | `60` | What it will cost | A monthly estimate from the plan's resources and an invented price list, plus the model's tokens from course 2's ledger, in pounds | (none: `decimal`) | Prices added as floats; hours in a month taken as 720 for every month |
| 6.2 | `62` | Budgets and alerts as code | An AWS Budgets and an Azure Cost Management budget written as Terraform, with alerts on actual and forecast spend to a named person, checked from the plan | (none) | An alert on actual spend only, which fires after the money is gone |
| 6.3 | `64` | Alert rules you have tested | Recorded daily costs played through the alert rules: a spike, a slow climb and a quiet month, each with the alert it must raise or not | (none) | A forecast alert that fires every day once crossed |
| 6.4 | `66` | The runbook | A runbook as data: deploy, roll back, rotate a secret, add a user, restore a backup, answer each alert; each entry with its command, who may run it and how to check it worked, checked against the pipeline and the plan | (none) | A runbook step that names a command the pipeline does not have |
| 6.5 | `68` | A restore drill and the handover | A restore from a recorded backup into a new database, timed against the firm's target; the handover checklist: every account, key and alert owned by the firm, and a person on their side who has run each runbook entry | (none) | A handover accepted with an account still owned by the engineer |
| 6.6 | `69` | Recap: what we learned | | | |

### Module 7 · Capstone (advanced): the acme-law client intake assistant

The first version of **[Law firms 1, the client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant)**, from iCode's law firms portfolio: the model extracts parties, matter type, key dates and urgency from an enquiry into a form and lists the names to check for conflicts of interest; the conflict check runs in the firm's own system, and a person decides whether to take the matter on. Everything from Modules 1 to 6, applied to one service.

| Step | ID | Title | The learner builds | Planted bugs |
|---|---|---|---|---|
| 7.1 | `70` | The brief and the data map | The firm's requirements as checks: UK only, sign-in with the firm's accounts, roles, retention, the audit log; a data map of where each piece of personal data goes | A flow to a host outside the UK passes |
| 7.2 | `71` | The intake service | Extraction of parties, matter type, key dates and urgency on recorded replies (course 2's structured output); every party name kept exactly as written; a missing fact flagged, never guessed; the conflict names listed, never decided | A missing date guessed; a party's name changed |
| 7.3 | `72` | The image and the pipeline | Modules 1 and 2 for the intake service: the image, the scan, the workflow with OIDC and promotion by digest | A deploy job that can run before the scan |
| 7.4 | `73` | Secrets, sign-in and roles | Modules 3 and 4: the model key from the store, tokens checked, intake officers and fee-earners separated | A fee-earner of another team reads an enquiry |
| 7.5 | `74` | The audit log | Every view of an enquiry recorded and chained | An export of enquiries left out of the log |
| 7.6 | `75` | The infrastructure | Module 5: the plan in a UK region, private, with the egress allow-list and retention | The model endpoint in a region outside the UK |
| 7.7 | `76` | Cost and alerts | Module 6's estimate and budget for the intake service | A budget with no owner |
| 7.8 | `77` | Handover | The runbook, the restore drill and the handover checklist for the firm's IT provider | A runbook out of step with the pipeline |
| 7.9 | `79` | Recap: what we learned | | |

## What's new here

Every lesson, with the existing lesson it builds on, or "new". Each "builds on" lesson is linked from the step and not taught again.

| Step | Builds on | What is new here |
|---|---|---|
| 0.1 Start here | Course 1, 3 and 5 step 0.1 (shape of the opening) | New: a Dockerfile read as an IT team reads it |
| 0.2 The pilot's secrets | Course 1 2.3 (secrets from the environment) | New: finding shared secrets, placeholders and references, findings that never repeat a secret |
| 1.1 An image the IT team accepts | Step 0.1 | New: multi-stage builds, digests, image size |
| 1.2 Settings checked at start-up | Course 1 2.3 (pydantic-settings) | New: failing fast in a container, settings per environment |
| 1.3 Health, readiness and a clean stop | Course 1 5.5 (health checks) | New: readiness against dependencies, `SIGTERM` |
| 1.4 What is inside the image | | New |
| 1.5 A local stack | | New |
| 2.1 A workflow that tests and builds | Course 1 6.8 (a CI workflow) | New: pinning actions, least permissions |
| 2.2 Signing in to the cloud with OIDC | Course 3 (scopes and tokens) | New: workload federation and trust policies |
| 2.3 Environments, approvals and promotion | | New |
| 2.4 Rolling back | | New |
| 2.5 The eval gate as a job | Course 5 Module 3 (the gate) | New: the gate as a deploy dependency |
| 3.1 A secret store | Step 0.2; course 1 2.3 | New |
| 3.2 Rotation without downtime | | New |
| 3.3 Nothing secret in a log | Course 1 5.5 (structured logs); course 5 1.3 (redaction) | New: redaction at the log boundary for secrets |
| 3.4 Secret scanning in CI | Step 0.2 | New: every commit of a pull request |
| 4.1 Checking a token | Course 1 5.2 (an API-key check); course 3 (access tokens) | New: JWT checks against a JWKS |
| 4.2 Roles and 403 | Course 3 (least privilege) | New: roles for people |
| 4.3 The browser's sign-in | | New |
| 4.4 One service calling another | Course 3 (a narrower token per system) | New: the client credentials flow |
| 4.5 An audit log | Course 1 6.6 (an audit trail of every change) | New: a hash chain, views as well as changes |
| 5.1 Reading a Terraform plan | | New |
| 5.2 Keeping data in the UK | | New |
| 5.3 A private network | | New |
| 5.4 What the service may reach | | New |
| 5.5 Encryption and retention | Course 1 6.7 (a time zone) | New |
| 6.1 What it will cost | Course 2 Module 6 (a cost ledger) | New: infrastructure as well as tokens |
| 6.2 Budgets and alerts as code | | New |
| 6.3 Alert rules you have tested | Course 5 Module 6 (alerts as tested code) | New: cost data |
| 6.4 The runbook | Course 1 6.8 (a handover note) | New: a runbook checked against the pipeline |
| 6.5 A restore drill and the handover | | New |
| 7.1 to 7.8 Capstone | Modules 1 to 6; course 2 (structured output) | New: applied to the intake assistant |

## Ends with

The acme-law client intake assistant, deployed in the firm's environment: an image the IT team accepts, built, scanned and promoted by a GitHub Actions pipeline that signs in to the cloud with OIDC; secrets in a store, rotated and kept out of logs; staff signed in through the firm's identity provider, with roles and a chained audit log; every resource in a UK region on a private network with an egress allow-list and retention; a budget with alerts; and a runbook and restore drill that the firm's IT provider has tried. When HQ builds the [icode-law-intake-assistant](https://github.com/IcodeNet/icode-law-intake-assistant) repository, it starts from the reviewed capstone solution.

## Next

- **[Course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone)** runs a whole engagement; its step 2.2 (risks and data protection) and Module 6 (the handover pack) link this course's data residency and handover.
- **The Forward Deployed newsletter:** edition 8 (pilot to production) can link Module 0, and Modules 1 to 4 once each is live and reviewed by Sun 24 Jan 2027; edition 10 (handover) can link Module 6 as further reading.

## Libraries

Pinned exactly in `pyproject.toml` when the module that uses them is written; each version is checked against PyPI then.

| Module | Adds |
|---|---|
| 0 | pydantic 2.14.4, packaging 26.4, pytest 9.2.0, uv 0.14.0, ruff 0.17.8, mypy 2.5.0 (the track's pins) |
| 1 | pydantic-settings 2.16.4, fastapi 0.168.5 and httpx 0.29.0 (course 1's pins), and pyyaml 6.0.5. uvicorn 0.58.0 runs in the image only: it is in step 1.1's runtime `requirements.in`, not installed for the tests |
| 2 | pyjwt 2.15.1 and cryptography 51.0.1 (course 3's pins) |
| 3 | boto3 1.45.8 and moto 5.2.7 |
| 4 | none beyond Modules 1 and 2 |
| 5 and 6 | none |
| 7 | the course 2 SDK the extraction uses, at course 2's pin |

Terraform itself is not installed by `npm run setup`: the tests read recorded plans. A learner who wants to run it installs it from [HashiCorp's guide](https://developer.hashicorp.com/terraform/install), and Module 5 names the command that checks it, as the course's other optional programs do.

## To check before the module that needs it is written

- Which regions each cloud's model endpoints are offered in for UK data (step 5.2), with sources dated when the step is written.
- Pricing used in Module 6 is invented on purpose; the lesson links each cloud's pricing page and says so.

## Departures from plans/fde-track.md

- **Terraform basics, not Terraform modules or state in depth.** The track names "Terraform basics". The course reads plans and writes small resources; remote state, workspaces and modules are linked, not taught.
- **Local emulators by default, both clouds where it is honest.** Where a free local emulator exists (LocalStack, Azurite) a learner may use it; where it does not, the step uses recorded responses and says so, rather than pretending an emulator exists.
- **Kubernetes is out of scope.** The service runs on a managed container platform (AWS App Runner or ECS, Azure Container Apps); a lesson names Kubernetes as further reading.
