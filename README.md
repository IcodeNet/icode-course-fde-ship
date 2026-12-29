# Ship it in the customer's environment

A pilot of an AI system runs on the engineer's laptop, with a key in a file, an open port and a model in whichever region was the default. A customer who says yes then asks for it in their own environment: their cloud account, their sign-in, their network, their rules about where client data goes, and their team able to run it. This course teaches the engineering between "it works" and "the customer runs it".

**The goal:** run an AI service where the customer runs things, in Python: a container image the customer's IT team accepts; CI/CD (continuous integration and continuous delivery: every change tested, built and released by a pipeline) in [GitHub Actions](https://docs.github.com/en/actions), signing in to the cloud with OIDC instead of a stored key; secrets in a secret store, rotated and kept out of logs; staff signed in through the customer's own identity provider with [OAuth 2.0](https://oauth.net/2/) and [OpenID Connect (OIDC)](https://openid.net/developers/how-connect-works/); network limits; client data kept in the UK; an audit log of who saw what; cost alerts; and a handover with a runbook the customer's team has tried. Tools: Docker, GitHub Actions, Terraform basics, and AWS and Azure through recorded responses and local emulators by default.

**What we build:** the client intake assistant for Acme Law, an invented firm of solicitors. It reads an enquiry from a would-be client, extracts the parties, the kind of matter, the key dates and how urgent it is into a form, and lists the names to check for conflicts of interest; a person decides whether the firm takes the matter on. It deals with sensitive personal data, sign-in, keeping data in the UK, audit logs and handover. It is the first version of [Law firms 1, icode-law-intake-assistant](https://github.com/IcodeNet/icode-law-intake-assistant), in iCode's law firms portfolio.

**Why:** a law firm cannot send client data to a service it does not control, so an AI system that only runs on a laptop is no use to it. At the end you can show an employer or a customer an AI service deployed in their own environment, secured, inside the UK and handed over to their team.

**Who it is for:** people who have finished [Production Python for AI engineers](https://github.com/IcodeNet/icode-course-fde-python), course 1 of the track, or who already work the way it teaches (uv, ruff, mypy, Pydantic, pytest with fakes and a FastAPI service). The other courses of the track help and are not required; each lesson links the one it builds on rather than teaching it again.

**Free and offline.** There is no cloud account, no Docker requirement, no API key and no charge. The tests read Dockerfiles, workflows and Terraform plans as text or JSON, and play the clouds with recorded responses, so they run offline, give the same answer every time and cost nothing; the repository's own tests fail any connection to another computer, and CI never reaches a cloud, a registry or a model provider. Running the same commands for real is optional: [LocalStack](https://docs.localstack.cloud/) for AWS and [Azurite](https://learn.microsoft.com/en-us/azure/storage/common/storage-use-azurite) for Azure storage run free on your own computer, and a step that offers a real cloud account is marked **paid-optional**, says what it costs and how to delete it, and passes its tests without it. Every client, enquiry, name, key, password and host is made up. `npm run setup` installs the packages the lessons use into the course's own Python environment, at the versions pinned in [`pyproject.toml`](pyproject.toml) and [`requirements.lock`](requirements.lock).

Every lesson connects a concept, the theory with links to official sources, check questions with explained answers, and a coding task with tests, in [Icode Workshop](https://github.com/IcodeNet/Icode-workshop), the course engine. The plan of the whole course is [`docs/course-plan.md`](docs/course-plan.md).

## The lessons

| # | Lesson | The idea | You build | Status |
|---|---|---|---|---|
| 0.1 | Start here | The goal, the main terms and the path, and what a customer's IT team looks for first in a Dockerfile | A review of the pilot's Dockerfile: an unpinned base image, secrets in `ENV` and `ARG`, `.env` copied in, a service only reachable inside its container, and root | Written |
| 0.2 | The pilot's secrets | A committed secret is a spent secret: find every one, tell it from a placeholder or a reference, and never repeat it | A scan of the pilot's repository and a review that says what to change | Written |
| 0.3 | Recap | What Module 0 solved | | Written |
| 1.1 | An image the IT team accepts | Two stages pinned by digest, packages with their hashes, a numbered user that cannot change its code; the built image checked, not only the recipe | The intake service's Dockerfile and `.dockerignore`, and a check of `docker image inspect` | Written |
| 1.2 | Settings checked at start-up | One image for every environment; settings read once and checked against the firm's rules, named by variable and never by value | A start-up that refuses to run with every reason | Written |
| 1.3 | Health, readiness and a clean stop | Liveness says alive, readiness says ready; checks run together with a time limit; a drain that finishes the work in flight | The probes and the drain, tested in memory | Written |
| 1.4 | What is inside the image | Block serious flaws that have a fix, watch the rest, waivers with an owner and an end date, licences checked from the SBOM | A gate over a scanner's report and an SBOM | Written |
| 1.5 | A local stack to run it with | Ports on this computer only, secrets by reference, pinned images, services that wait until what they need is healthy | A check of the Compose stack with PostgreSQL and LocalStack | Written |
| 1.6 | Recap | What Module 1 solved | | Written |
| 2.1 | A workflow that tests and builds | Actions pinned by full commit SHA, a token with the least it needs, no stranger's pull request run with the repository's secrets, test then build then scan | A check of the pipeline's workflow file | Written |
| 2.2 | Signing in to the cloud with OIDC | No stored cloud key: GitHub's token, trusted only for the job a trust policy names in full | IAM's condition rules and Azure's exact match, played on tokens signed in the tests | Written |
| 2.3 | Environments, approvals and promotion | A second person approves production; the image staging tested is promoted by digest, never rebuilt | Checks of the environments, the promotion and the deploy record | Written |
| 2.4 | Rolling back | The last image that succeeded where you are, deployed again through the same pipeline | The rollback target and the command that starts it | Written |
| 2.5 | The eval gate as a job | Course 5's gate before every deploy, and nothing that runs past a failed gate | A check of the pipeline, a run played offline, and the gate report's verdict | Written |
| 2.6 | Recap | What Module 2 solved | | Written |
| 3.1 | A secret store, read at start-up | Secrets by name from a store the service signs in to with no key; refuse to start without them; never in a child process | A start-up read of Secrets Manager, played by moto, with a cache | Written |
| 3.2 | Rotation without downtime | Two valid keys during the change; the old one revoked only when nothing can hold it | AWS's rotation steps, and a whole rotation played with no failed request | Written |
| 3.3 | Nothing secret in a log | Secrets by value, and names, emails and UK phone numbers in a normal form, out of every line and traceback | A logging filter | Written |
| 3.4 | Secret scanning in CI | Every commit of a pull request, not only the last; an allow-list by fingerprint | A scan of a recorded pull request, and a pre-commit hook | Written |
| 3.5 | Recap | What Module 3 solved | | Written |
| 4.1 | Checking a token | A token from the firm's identity provider on every request: the key found by its `kid`, a rotation taken without a restart, and a 401 that says how to sign in, never why | The token check, with a key cache that follows Microsoft's advice | Written |
| 4.2 | Roles and 403 | The firm's groups as roles, each route open to the least set, nothing by default, and 403 for a signed-in person without the right | Roles, the decision for each request, and a check of the route table | Written |
| 4.3 | The browser's sign-in | The authorisation code flow with PKCE, a state used once and bound to the browser, the nonce checked, a cookie scripts cannot read | The sign-in against a fake identity provider in memory | Written |
| 4.4 | One service calling another | The service signed in as itself, with no secret, for one audience at a time; a person's token never passed on | The token request, a cache renewed early, and the outgoing headers | Written |
| 4.5 | An audit log nobody can quietly change | Who, what and when for every view and change, chained by hashes and anchored, with no client's words in it | The log, and a check that finds an edit, a removal and a cut end | Written |
| 4.6 | Recap | What Module 4 solved | | Written |
| 5.1 | Reading a Terraform plan | The plan says what will be created, changed and destroyed before anything is; a replace destroys, and a database is never destroyed | A reading of `terraform show -json`, and a check that refuses a plan that destroys a database | Written |
| 5.2 | Keeping data in the UK | Every resource and every copy in `uksouth`, `ukwest` or `eu-west-2`: replicated backups, replicas, geo-redundant pairs, the model's processing; global services decided by a person | A residency check of the plan | Written |
| 5.3 | A private network | No public address, nothing open to every address in IPv4 or IPv6, the offices and VPN as the only way in on port 443, and the document store reachable only through the firm's network | Checks of the inbound rules and of everything public | Written |
| 5.4 | What the service may reach | Three hosts by full name, no wildcard, HTTPS only; the firewall and the service's own calls checked against one list | Checks of the firewall's allow-list, the outbound rules and a day's calls | Written |
| 5.5 | Encryption and keeping data only as long as needed | The firm's own key on every store; a declined enquiry deleted 30 days after the decision, in UK days; the audit log kept | An encryption check of the plan and the day's deletions | Written |
| 5.6 | Recap | What Module 5 solved | | Written |
| 6.1 | What it will cost | Each resource in the plan priced for the real hours of the month, plus the model's calls from course 2's ledger, in exact decimals rounded once; an unknown price is never treated as zero | A monthly estimate in pounds | Written |
| 6.2 | Budgets and alerts as code | A budget in each cloud, watching cost, with an alert on actual and one on forecast spend, each reaching a named person at the firm | A check of the AWS and Azure budgets in the plan | Written |
| 6.3 | Alert rules you have tested | An actual alert once a month, a forecast alert only when it crosses again, and a spike against the week before, played on recorded months | The rules played on a quiet month, a slow climb and a spike | Written |
| 6.4 | The runbook | Every task and every alert with a command, who may run it and how to check it; each command checked against the pipeline's workflows and inputs | A runbook as data, and its check | Written |
| 6.5 | A restore drill and the handover | A restore into a new database, timed from the failure against the firm's RTO and RPO and counted table by table; everything owned and run by the firm | Checks of the drill and of the handover | Written |
| 6.6 | Recap | What Module 6 solved | | Written |
| 7.1 | The brief and the data map | The capstone starts from the firm's brief, and every flow of personal data in the UK with a purpose and a retention | A check of the data map against the brief | Written |
| 7.2 | The intake service | The model's reply read into the intake form: every name exactly as written, every date from the client's own words or missing, conflicts listed for a person | The form, from recorded replies | Written |
| 7.3 | The image and the pipeline | Modules 1 and 2 applied: every stage pinned, a numbered user, no deploy before the tests and the scan | Checks of the image and the pipeline | Written |
| 7.4 | Secrets, sign-in and roles | Modules 3 and 4 applied: the current model key or no start; intake officers and fee-earners each see their part | The start-up and the reading rule | Written |
| 7.5 | The audit log | Every view, export and change, one chained entry per enquiry, checked against the service's own request log | The log and its check | Written |
| 7.6 | The infrastructure | Module 5 applied: the UK, the model's processing included, nothing public, three hosts out, 30 days | One check of the plan | Written |
| 7.7 | Cost and alerts | Module 6 applied: each budget the estimate with 20% to spare, with an owner and a forecast alert | A check of the budgets | Written |
| 7.8 | Handover | The runbook in step with the pipeline, and a checklist closed only when the firm owns and has run everything | The handover checklist | Written |
| 7.9 | Recap | What Module 7 and the course solved | | Written |

The # column is the step number that the workshop shows: the module, a dot, and the step's place in the module.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), covers the same ground as Modules 0 to 4; Module 5 is further reading on securing. Edition 10, "Handover and hiring" (Tuesday 2 February 2027), has Modules 6 and 7 as further reading beside course 8.

## Where this course fits

It is course 7 of the **forward deployed AI engineer** track. A forward deployed engineer works inside a customer's organisation: they find the problem, build a working AI system, take it into production and stay until the customer's team has adopted it.

1. [Production Python for AI engineers](https://github.com/IcodeNet/icode-course-fde-python): the engineering under every AI system.
2. [Calling frontier models in production](https://github.com/IcodeNet/icode-course-fde-models): calling hosted models safely.
3. [MCP servers and agent skills for customer systems](https://github.com/IcodeNet/icode-course-fde-agents).
4. [Retrieval in the enterprise](https://github.com/IcodeNet/icode-course-fde-retrieval).
5. [Eval gates and production monitoring](https://github.com/IcodeNet/icode-course-fde-evals).
6. [Data pipelines for AI](https://github.com/IcodeNet/icode-course-fde-data): the course before this one.
7. **This course:** shipping, securing and handing over an AI service in the customer's environment. Its capstone builds the first version of the client intake assistant, [icode-law-intake-assistant](https://github.com/IcodeNet/icode-law-intake-assistant), a project in iCode's law firms portfolio.
8. [The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone): the course after this one, a whole engagement from first meeting to handover.

[Azure AI Search for Apps and Agents](https://github.com/IcodeNet/senior-ai-engineer-labs) teaches cloud design on Azure in more depth than Module 5.

## What you need

- **Python 3.12 or later**, from [python.org](https://www.python.org/downloads/).
- **Node.js 22.13 or later**, with npm. You write Python; Node.js runs Icode Workshop.
- **Git.**
- **Optional: [Docker Engine](https://docs.docker.com/engine/install/) or [Podman](https://podman.io/docs/installation)**, to build the images and run the local emulators yourself, from Module 1. No test needs it.
- **Optional: [Ollama](https://ollama.com/download)**, to try the capstone's extraction on a real model for free. `npm run local-model` checks it and prepares the course's model. No test needs it.

## Start

```sh
git clone https://github.com/IcodeNet/icode-course-fde-ship.git
cd icode-course-fde-ship/course
npm run help     # shows the set-up step by step; it only looks, so run it whenever you are unsure
npm run setup    # installs the course engine and a private Python environment in course/.venv
npm run doctor   # checks the engine, Node.js, Python, the packages, and whether Ollama runs (optional)
npm start        # opens the workshop at http://127.0.0.1:5173
```

Run every `npm` command in the `course` folder. `npm run setup` installs the exact package versions from `requirements.lock` into a virtual environment, a private folder of Python packages, so nothing is installed system-wide. It then checks that the installed versions are the ones the lock pins (`icode/lock_check.py`); pip checks a package's hash, its fingerprint in the lock, only when it downloads it, so to reinstall everything from the lock, delete `course/.venv` and run `npm run setup` again. Run it again after you pull: each module adds the packages it uses.

Pick a lesson, edit **Your code**, then choose **Run tests**. Your work is saved in `course/.workshop/`, which git ignores. **Reset your code to the starter** brings the starter back and keeps a backup.

Each lesson has commands to run yourself, in the step's own folder:

```sh
cd course
source .venv/bin/activate                          # Windows: .venv\Scripts\activate
cd .workshop/tracks/python/playgrounds/02          # the step's folder: 02 for step 0.2
python main.py
```

The folder is the step's ID; [`docs/authoring.md`](docs/authoring.md#reserved-ids) lists every ID with its step number.

### Run it in the cloud (GitHub Codespaces)

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/IcodeNet/icode-course-fde-ship)

The dev container comes with Node.js 22, Python 3.12 and Git. When the codespace is created it runs `cd course && npm run setup`; each time a client attaches, the workshop starts and opens in a browser tab (port 5173). Keep the forwarded ports private, the default. A codespace runs under your own GitHub account and uses its monthly allowance ([how Codespaces use is measured](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces)). Stop it when you take a break. Your progress in `course/.workshop/` lives in the codespace, not in git, so pushing does not save it, and deleting the codespace deletes your progress. Before you delete it, download that folder or copy the files you want to keep.

## Course commands

From `course/`:

| Command | What it does |
|---|---|
| `npm run help` | A set-up tutorial in the terminal: shows what is done, explains each step and gives the next command. It changes nothing |
| `npm run setup` | Installs the engine and the Python environment, with Pydantic, packaging, pytest, uv, ruff and mypy |
| `npm run doctor` | Checks the engine, Node.js, Python, the packages and the uv, ruff and mypy commands, and says whether Ollama runs |
| `npm run local-model` | Optional: checks Ollama, starts it, and downloads the course's free model, llama3.2. It installs no program itself |
| `npm start` | Starts the workshop |
| `npm run validate` | Checks the course structure and the check questions |
| `npm run typecheck` | mypy in strict mode on each solution's code, then `ruff check` and `ruff format --check` |
| `npm test` | Checks that every starter fails, every solution passes, and the learner journey works. Each step runs within its own time limit, the one a learner gets: 15 seconds, or the `testTimeoutSeconds` in its `lab.json` |
| `npm run test:tools` | Unit tests for the course's runner scripts, then the repository's own tests |
| `npm run test:browser` | The learner journey in the real workshop, in a headless browser (`npx playwright install chromium` once first) |
| `npm run certificate -- --name "Your name"` | Issues a certificate once every coding task passes |

The repository's own tests, in [`tests/`](tests/), check that the pins agree, that every step has the same tests and given files in its starter and solution, that each starter's functions only say "Not implemented", that no file holds anything that looks like a key, a token or a real password, that no test reaches another computer, and that each lesson's tests catch the bugs planted in copies of its solution.

## Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push and pull request: the link checker's unit tests and a JSON check of the manifests (`verify`), then set-up, the doctor, `typecheck`, the tooling and repository tests, `validate`, the engine acceptance and the browser acceptance (`course`). No step needs a cloud account, Docker, an API key or Ollama. Set-up and the browser install (`npx playwright install --with-deps chromium`) download packages, so they need the network; the tests after them do not. [`.github/workflows/links.yml`](.github/workflows/links.yml) checks external links in changed Markdown files on pull requests, and every link every night.

## Reporting a problem

In the workshop, the flag in each step header (**Report a problem with this step**) opens a new issue with the step and versions filled in. You can also open one from [Issues](https://github.com/IcodeNet/icode-course-fde-ship/issues/new/choose). Never include keys, tokens or personal data.

## Licence

[MIT](LICENSE), copyright iCode.net Limited.
