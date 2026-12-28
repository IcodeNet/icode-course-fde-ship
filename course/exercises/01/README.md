# Start here: the goal, the terms and the path

## Concept

A pilot proves that an AI system can help. It runs on the engineer's laptop, with a key in a file, an open port and a model in another country, and for two weeks nobody minds. Then the customer says yes, and asks for it to run in **their** environment: their cloud account, their sign-in, their network, their rules about where client data may go, and their team able to run it after the engineer leaves. Most pilots never get there. This course teaches the engineering that takes an AI service from a working pilot to a service the customer runs.

**The goal.** By the end of this course, you ship an AI service in the customer's environment, in Python: you put it in a container image that the customer's IT team accepts, build and deploy it with CI/CD (continuous integration and continuous delivery: every change is tested, built and released by a pipeline, not by hand) in GitHub Actions, keep its secrets in a secret store and out of the code, sign people in through the customer's own identity provider with OAuth and OIDC, limit what it can reach on the network, keep client data in the UK, record who saw what in an audit log, raise an alert before the cloud bill surprises anyone, and hand it over with a runbook the customer's team can follow. What we build is a law firm's **client intake assistant**: it reads an enquiry from a would-be client and fills in a form for a person to check. It is the first version of [icode-law-intake-assistant](https://github.com/IcodeNet/icode-law-intake-assistant), a project in iCode's law firms portfolio. Why: a law firm cannot send client data to a service it does not control, so an AI system that only runs on a laptop is no use to it; at the end you can show an employer or a customer an AI service deployed in their own environment and handed over to their team.

**Who it is for.** You write production Python: you have finished [Production Python for AI engineers](https://github.com/IcodeNet/icode-course-fde-python), course 1 of the track, or you already work the way it teaches (uv, ruff, mypy, Pydantic, pytest with fakes, and a FastAPI service with settings from the environment and a health check). You have used a terminal and git. You need no cloud account, no Docker and no API key, and no knowledge of law.

**How it runs.** Every example follows Acme Law, an invented firm of solicitors with offices in the English Midlands. Its pilot of the intake assistant is a FastAPI service, run by uvicorn (the program that serves a FastAPI app over HTTP). Every client, enquiry, name, key and password in the course is made up. `npm run setup` installs the course's packages into its own Python environment. The tests read files and recorded replies, so they run offline, give the same answer every time and cost nothing. Where a lesson shows a cloud, it uses a local emulator, a program on your own computer that answers like the cloud service: LocalStack for AWS and Azurite for Azure storage. Both are optional, and no test needs them.

```text
Module 0   start here: the goal, the terms, the pilot's Dockerfile and the pilot's secrets
Module 1   a container the customer can run: the image, settings at start-up, health checks, scans, a local stack
Module 2   CI/CD with GitHub Actions: a pipeline that tests and builds, sign-in to the cloud with OIDC, approvals
Module 3   secrets and configuration: a secret store, rotation, redaction in logs and secret scanning in CI
Module 4   sign-in with OAuth and OIDC: tokens checked by the service, roles, the browser flow and an audit log
Module 5   network limits and data residency: Terraform plans, UK regions, private networks and retention
Module 6   cost alerts and handover: an estimate, budgets and alerts as code, a runbook and a restore drill
Module 7   capstone (advanced): the acme-law client intake assistant
```

Modules 0 to 5 are written. Modules 6 and 7 are coming soon, and [the course plan](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/docs/course-plan.md) describes them. Each module starts with what the module before it leaves unsolved.

**New to Icode Workshop?** Watch how it works before you go on: the [short video](https://cdn.jsdelivr.net/gh/IcodeNet/Icode-workshop@bd0797be1fec09676fd2e42664b6fc4026d1062d/docs/video/workshop-how-it-works-90s.mp4) (1 minute 24 seconds) or the [full tour](https://cdn.jsdelivr.net/gh/IcodeNet/Icode-workshop@bd0797be1fec09676fd2e42664b6fc4026d1062d/docs/video/workshop-how-it-works-3min.mp4) (3 minutes 20 seconds). Both show how to read a lesson, run the tests, reset your code and compare it with the solution. They are filmed in another iCode course, so the lessons look different and the buttons are the same. The voice is AI-generated, and [captions](https://github.com/IcodeNet/Icode-workshop/tree/main/docs/video) are available.

## Theory

**The main terms.** These come up in every module.

| Term | What it means | At Acme Law |
|---|---|---|
| Container image | A packaged copy of the service with everything it needs to run (Python, the packages, the code), built from a recipe called a Dockerfile. A **container** is one running copy of an image | `acme-law/intake:1.0.0`, built once and run the same way on a laptop, in CI and in the cloud |
| CI/CD | Continuous integration and continuous delivery: a pipeline runs the tests on every change, builds the image and releases it, so no release depends on one person's laptop | A GitHub Actions workflow that tests, builds, scans and deploys the intake service |
| Secret | A value that gives access to something: an API key, a password, a signing key. It is kept in a **secret store**, never in the code, the image or the repository | The model provider's key and the database password, kept in AWS Secrets Manager or Azure Key Vault |
| Sign-in (OAuth and OIDC) | OAuth 2.0 is the standard way for a program to get an **access token**, a short-lived pass that says what its holder may do. OpenID Connect (OIDC) adds who the person is, in an **ID token**. The customer's **identity provider** (the service that holds their staff accounts, such as Microsoft Entra ID) issues both | A fee-earner (a solicitor or other lawyer whose time is billed) signs in with the firm's own account; the service checks the token on every request |
| Network limits | Rules on what can reach the service and what the service can reach: private addresses, firewall rules, and a short list of outside hosts it may call | Only the firm's offices and its VPN (virtual private network: an encrypted link that puts a remote laptop on the office network) reach the service; the service reaches only its database and the model provider |
| Data residency | Where data is stored and processed, by country or region. A cloud **region** is a group of data centres in one area, such as `uksouth` (Azure, London) or `eu-west-2` (AWS, London) | Client data stays in UK regions, as the firm's data protection policy under UK GDPR (the UK's data protection law) requires |
| Audit log | A record of who did what, and when, that nobody can quietly change | "Intake officer J. Example opened enquiry ENQ-0042 at 09:14" |
| Cost alert | A budget on the cloud bill, with a rule that tells a named person before it is spent | An email to the practice manager when the month's forecast passes £150 |
| Handover | The point at which the customer's own team runs the service, with a runbook (step-by-step instructions for each routine task and each failure), access they control, and no dependence on the engineer | The firm's IT provider can deploy, roll back, rotate a key and restore a backup without calling us |

How they differ:

- A **container image** is what is shipped; **CI/CD** is how it is built and shipped on every change. The image is the same everywhere; only its settings change.
- A **secret** gives access to a *system*; **sign-in** proves who a *person or program* is. The service holds secrets to reach the model and the database, and checks a token to know who is asking.
- **OAuth** answers "what may this caller do?" with an access token; **OIDC** adds "who is this person?" with an ID token. A service checks the access token on every request; the web front end reads the ID token to show who is signed in.
- **Network limits** say who can *reach* the service; **sign-in** says who may *use* it. A request needs both.
- **Data residency** is about *where* data is; the **audit log** is about *who touched it*. A regulator, or the firm's own compliance officer, asks about both.
- A **cost alert** watches money; **handover** is the moment the customer watches everything else themselves.

**Where this course fits.** It is course 7 of the **forward deployed AI engineer** track: engineers who build AI systems inside a customer's organisation and stay until the customer's team runs them.

| Course | What it adds | Status |
|---|---|---|
| 1. [Production Python for AI engineers](https://github.com/IcodeNet/icode-course-fde-python) | Projects, checks, validation, tests, calls to other systems and a service | Written |
| 2. [Calling frontier models in production](https://github.com/IcodeNet/icode-course-fde-models) | Calling hosted models safely, tested on recorded replies | Being written |
| 3. [MCP servers and agent skills for customer systems](https://github.com/IcodeNet/icode-course-fde-agents) | Giving agents safe access to a customer's systems | Being written |
| 4. [Retrieval in the enterprise](https://github.com/IcodeNet/icode-course-fde-retrieval) | Finding the right passage in a customer's own documents | Being written |
| 5. [Eval gates and production monitoring](https://github.com/IcodeNet/icode-course-fde-evals) | Proving the system works before release, and watching it after | Being written |
| 6. [Data pipelines for AI](https://github.com/IcodeNet/icode-course-fde-data) | Moving and preparing a customer's data for AI | Coming soon |
| **7. Ship it in the customer's environment (this course)** | Containers, deployment, security and handover where the customer runs things | Modules 0 to 4 written |
| 8. [The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone) | A whole engagement, from first meeting to handover | Being written |

[Course 6, Data pipelines for AI](https://github.com/IcodeNet/icode-course-fde-data) comes before this course and moves a customer's data into its AI systems; this course runs those systems where the customer runs things. [Course 5, Eval gates and production monitoring](https://github.com/IcodeNet/icode-course-fde-evals) watches a system in production; this course deploys the service it watches. After this course, [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone) runs a whole engagement, and hands over what this course teaches you to deploy. [Azure AI Search for Apps and Agents](https://github.com/IcodeNet/senior-ai-engineer-labs) teaches cloud design on Azure in more depth.

**What it costs: nothing.** No step needs a cloud account, an API key or a paid service. Where a lesson shows AWS or Azure, the tests read recorded files in the shape the cloud sends, and you may try the same commands against a local emulator on your own computer. A step that *can* use a real cloud account is marked **paid-optional**: its lesson says what is created, what it costs and how to delete it, and its tests still pass without it.

**Optional, free: Docker.** [Docker Engine](https://docs.docker.com/engine/install/) or [Podman](https://podman.io/docs/installation) runs containers on your own computer. No test needs either: the tests read Dockerfiles as text. From Module 1 you can build and run the images yourself, and run LocalStack and Azurite in containers. Module 0 does not use it.

**Optional, free: Terraform.** [Terraform](https://developer.hashicorp.com/terraform/install) makes the plans that Module 5 reads; `terraform -help` checks it, by listing its commands. No test needs it: Module 5's tests read recorded plans.

**A step.** Each step is a folder with a lesson (this page), a starter (`problem/`, shown as **Starter**), tests and a reference solution (`solution/`, shown as **Solution**). You edit your own copy of the starter in **Your code**, and the tests run with **Run tests**. A starter fails with `Not implemented: <function>` until you write the function. The tests are the specification: read them before you write code. [Step 0.1 of course 1](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/01/README.md) explains the workshop's buttons in full.

**What the firm's IT team reads first.** Acme Law's IT manager will not run anything they cannot read. The first thing they open is the pilot's [Dockerfile](https://docs.docker.com/reference/dockerfile/), the recipe for its container image. Each line is an **instruction**: a keyword such as `FROM` (the image to start from), `COPY` (files from your folder into the image), `ENV` (a setting baked into the image), `ARG` (a value used only while the image is built), `USER` (who the service runs as) and `CMD` (the command that starts it). A line that ends with `\` carries on onto the next one. Five kinds of problem in a Dockerfile make an IT team refuse it, and each has a reason:

1. **A base image with no version.** `FROM python` and `FROM python:latest` mean "whatever is newest today": a different Python, even a different major version, next month, and nobody chose the change. A tag such as `python:3.12-slim` is better, and it is still not exact. Tags are mutable: the publisher moves `3.12-slim` to each new patch release and security rebuild, so it selects a *series* (Python 3.12, slim), not one image. Only a **digest** (`python:3.12-slim@sha256:…`, a fingerprint of the image's exact contents) pins the exact image you tested, and a build from it is the same every time. In production, pin the base image by digest, as [Docker's best practices](https://docs.docker.com/build/building/best-practices/#pin-base-image-versions) advise, and let a tool such as Renovate (which this repository already uses for its own updates) propose each new digest as a reviewed change; Module 1 does that. This step's check is the IT team's first, weaker rule: a tag that names a series is accepted, `latest` and no tag are not. Careful: in `registry.acme-law.example:5000/python` the `:5000` is the registry's port, not a tag.
2. **A secret in `ENV` or `ARG`.** Every `ENV` value is stored in the image, and anyone who can pull the image can read it with `docker inspect`. `ARG` values are not set when the container runs, but the image's history keeps them, so [Docker's own guide](https://docs.docker.com/build/building/secrets/) says to pass a secret to a build as a **build secret** instead. Module 3 keeps the service's secrets in a secret store.
3. **`COPY . .` with nothing kept out.** `COPY .` copies the whole folder, including a `.env` file of local settings and keys. A [`.dockerignore` file](https://docs.docker.com/build/concepts/context/#dockerignore-files) lists what stays out. Its last line that matches a file decides, and a line starting with `!` lets the file back in, so `.env*` followed by `!.env` lets `.env` in again.
4. **A service that listens on `127.0.0.1`.** `127.0.0.1`, also called `localhost`, is the computer's own address. Inside a container it is the container's own address, so nothing outside can reach the service. [uvicorn's default host is `127.0.0.1`](https://uvicorn.dev/settings/), so a `CMD` that runs uvicorn with no `--host` has the same problem; in a container the service listens on `0.0.0.0` (every address the container has), and the network rules of Module 5 decide who may connect.
5. **A service that runs as root.** Without a `USER` instruction a container runs as root, the all-powerful user, so a flaw in the service hands an attacker root inside the container. [Docker's best practices](https://docs.docker.com/build/building/best-practices/#user) say to run as a user with no special rights. Only the last stage of a Dockerfile (everything after the last `FROM`) becomes the image, so the user that counts is the final stage's. A stage built from an earlier stage (`FROM base`, after `FROM python:3.12-slim AS base`) starts with that stage's user. A stage built from an image starts with that image's own user: root for most images, including `python`, though a few (such as the distroless `:nonroot` images) set another. A review of the Dockerfile alone cannot see the image's user, so it asks for a `USER` that says so; each `USER` in the stage then changes it.

## Check questions

```question
id: secret-or-sign-in
prompt: The intake service holds the model provider's key and also checks a fee-earner's access token. What is the difference?
options:
  - They are the same thing, two names for a password
  - The key is a secret that lets the service reach a system; the token proves who is asking the service, and what they may do
  - The key is for people and the token is for programs
answer: The key is a secret that lets the service reach a system; the token proves who is asking the service, and what they may do
explanation: >-
  The service uses the key on its way out, to call the model. It checks the token on the way in, on every request.
  Module 3 keeps the key in a secret store; Module 4 checks the token.
```

```question
id: why-uk-region
prompt: Why does it matter which cloud region the intake service and its database run in?
options:
  - Regions only change the price
  - The firm's data protection policy says where client data may be stored and processed, and a region is a place
  - A region only matters for speed
answer: The firm's data protection policy says where client data may be stored and processed, and a region is a place
explanation: >-
  An enquiry holds personal data about a would-be client. The firm decides where that data may go, under UK GDPR and its
  own policy, and a service deployed to the wrong region breaks the promise however well it works. Module 5 checks
  every resource's region before anything is created.
```

```question
id: latest-tag
prompt: The pilot's Dockerfile starts with FROM python:latest. What goes wrong?
options:
  - Nothing, because latest is always the safest version
  - The same Dockerfile builds a different image whenever a new Python image is published, so a release can change without anyone choosing it
  - The build fails, because latest is not a real tag
answer: The same Dockerfile builds a different image whenever a new Python image is published, so a release can change without anyone choosing it
explanation: >-
  latest is just a tag that moves. A version tag such as 3.12-slim moves too, but only within one series of patch
  releases; a digest is the only reference that means the image you tested is exactly the image you ship.
```

```question
id: localhost-in-container
prompt: The service starts with uvicorn intake.app:app --host 127.0.0.1. It works on the laptop and nobody can reach it in a container. Why?
options:
  - Containers block every port
  - 127.0.0.1 is the container's own address, so only programs inside the same container can connect
  - uvicorn does not run in containers
answer: 127.0.0.1 is the container's own address, so only programs inside the same container can connect
explanation: >-
  On a laptop, your browser and the service share the same computer, so 127.0.0.1 works. A container has its own network
  addresses, so the service listens on 0.0.0.0 and the network rules decide who may connect.
```

```question
id: handover-means
prompt: In your own words, when has a service been handed over?
answer: >-
  When the customer's own team can run it without the engineer: deploy a change, roll back, rotate a secret, restore a
  backup and answer an alert, with a runbook they have tried, and with every account and key in their own hands.
explanation: >-
  A service that only its builder can run is still a pilot. Module 6 writes the runbook and runs a restore drill, and the
  capstone ends with the handover.
```

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), on the gap between a pilot and a service a customer runs.

## Hands-on

Before the lessons, read the pilot's Dockerfile the way Acme Law's IT manager will. `main.py` holds `PILOT_DOCKERFILE`, the Dockerfile the pilot left behind, and `PILOT_DOCKERIGNORE`, which is `None` because the pilot has no `.dockerignore` file. Write four functions, and read `test_main.py` first:

- `instructions(text)` reads a Dockerfile into its instructions, each with the line it starts on, its keyword in capitals and its arguments. Comments and blank lines are skipped, and a line that ends with `\` joins the next.
- `is_pinned(image)` says whether an image reference names a version: a tag other than `latest`, or a digest (the only exact pin).
- `excludes_env(dockerignore)` says whether a `.dockerignore` file keeps `.env` out of the image, with the last matching line deciding.
- `dockerfile_problems(text, dockerignore)` returns one line for each problem of the five kinds above, in the order of its docstring, and an empty list for a Dockerfile the IT team would accept. The given helpers `_words`, `_hosts` and `_setting_names` split an instruction's arguments for you.

Press **Run tests**. Red at the start is normal.

**Then run it.** Leave the terminal that runs `npm start` open. Open a second one, go to the `course` folder in it, and run:

```sh
source .venv/bin/activate
cd .workshop/tracks/python/playgrounds/01   # this step's folder: 01 is step 0.1
python main.py
```

On Windows, activate with `.venv\Scripts\activate`. The pilot's Dockerfile has six findings of five kinds (two of them secrets). Module 1 writes the one the IT team accepts.

## Recap and next

You know the goal of the course, its main terms and how they differ, where it sits on the forward deployed AI engineer track, that it costs nothing, and what an IT team looks for first in a Dockerfile. **Next:** step 0.2, the pilot's repository, and the secrets it has already shared.
