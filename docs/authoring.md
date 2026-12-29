# Authoring a course

A short guide to building a course from this template. The engine's own reference is `docs/course-authoring.md` in the [Icode Workshop repository](https://github.com/IcodeNet/Icode-workshop), with check questions in `docs/check-questions.md` and actions, indicators and sidecars in `docs/course-operations.md`.

All commands run in `course/`.

## How the course is laid out

```text
course/
  course.json              title, repository, tracks, modules and step order
  exercises/NN/
    lab.json               title, description, runtime, entry, test script
    README.md              the lesson
    problem/               failing starter (main.py), tests (test_main.py), pytest.ini, given files (recorded files such as `pilot.json`)
    solution/              passing solution, the same tests, pytest.ini and given files
  icode/                   runner scripts, the Python environment (python-env.mjs, with lock_check.py, which checks the installed versions against requirements.lock) and the engine pin (engine.json)
pyproject.toml             the course's libraries and tools, pinned exactly, and the ruff settings for the repository
requirements.lock          every Python package, pinned; `npm run setup` installs it into course/.venv
tests/                     the repository's own tests: pins, step shape, library behaviour and planted bugs
```

Learners see step numbers within each module (`0.1`, `1.1`): the number at the start of the module title, a dot, and the step's position in the module. Folder IDs are internal two-digit IDs, unique across the course.

The rule for folder IDs: a block per module, ascending, recap last; never reuse an ID a published course has used, so gaps are fine. Each module owns the block `M0`–`M9`, where M is its number (Module 1 owns `10`–`19`, Module 2 owns `20`–`29`). Its steps take IDs in ascending order, and its recap is the module's last step. A new course starts each block at its first ID, with Module 0 starting at `01`. Once a course is published, keep its step IDs. Step IDs rise in order within a module; only the recap may sit out of order. Never reuse an ID a published course has used. To add a step later, pick an unused ID that keeps the order. Numbering steps with spare IDs between them (for example `10`, `12`, `14`) leaves room. The engine keeps a learner's saved code, completion and recap answers under the step ID: renumbering a published step loses them, and reusing an old ID shows one step's saved work on another. Write a step as its learner number, such as step 1.2, and give the folder ID only where a path needs it.

### Reserved IDs

Every folder ID this course uses, with its learner number. Add a line when a step is added, and never take a line out: an ID stays reserved once a published course has used it.

| Folder ID | Step | Title |
|---|---|---|
| `01` | 0.1 | Start here: the goal, the terms and the path |
| `02` | 0.2 | The pilot's secrets |
| `09` | 0.3 | Recap: what we learned (Module 0) |
| `10` | 1.1 | An image the IT team accepts |
| `12` | 1.2 | Settings checked at start-up |
| `14` | 1.3 | Health, readiness and a clean stop |
| `16` | 1.4 | What is inside the image |
| `18` | 1.5 | A local stack to run it with |
| `19` | 1.6 | Recap: what we learned (Module 1) |
| `20` | 2.1 | A workflow that tests and builds |
| `22` | 2.2 | Signing in to the cloud with OIDC |
| `24` | 2.3 | Environments, approvals and promotion |
| `26` | 2.4 | Rolling back |
| `28` | 2.5 | The eval gate as a job |
| `29` | 2.6 | Recap: what we learned (Module 2) |
| `30` | 3.1 | A secret store, read at start-up |
| `32` | 3.2 | Rotation without downtime |
| `34` | 3.3 | Nothing secret in a log |
| `36` | 3.4 | Secret scanning in CI |
| `39` | 3.5 | Recap: what we learned (Module 3) |
| `40` | 4.1 | Checking a token |
| `42` | 4.2 | Roles and 403 |
| `44` | 4.3 | The browser's sign-in |
| `46` | 4.4 | One service calling another |
| `48` | 4.5 | An audit log nobody can quietly change |
| `49` | 4.6 | Recap: what we learned (Module 4) |
| `50` | 5.1 | Reading a Terraform plan |
| `52` | 5.2 | Keeping data in the UK |
| `54` | 5.3 | A private network |
| `56` | 5.4 | What the service may reach |
| `58` | 5.5 | Encryption and keeping data only as long as needed |
| `59` | 5.6 | Recap: what we learned (Module 5) |
| `60` | 6.1 | What it will cost |
| `62` | 6.2 | Budgets and alerts as code |
| `64` | 6.3 | Alert rules you have tested |
| `66` | 6.4 | The runbook |
| `68` | 6.5 | A restore drill and the handover |
| `69` | 6.6 | Recap: what we learned (Module 6) |
| `70` | 7.1 | The brief and the data map |
| `71` | 7.2 | The intake service |
| `72` | 7.3 | The image and the pipeline |
| `73` | 7.4 | Secrets, sign-in and roles |
| `74` | 7.5 | The audit log |
| `75` | 7.6 | The infrastructure |
| `76` | 7.7 | Cost and alerts |
| `77` | 7.8 | Handover |
| `79` | 7.9 | Recap: what we learned (Module 7) |

The free IDs `03`–`08`, `11`, `13`, `15`, `17`, `21`, `23`, `25`, `27`, `31`, `33`, `35`, `37`, `38`, `41`, `43`, `45`, `47`, `51`, `53`, `55`, `57`, `61`, `63`, `65`, `67` and `78` leave room for steps added later.

## Plan the course

Write the plan before the lessons: problem, goal, main terms, before, lessons, ends with, next. [AGENTS.md](../AGENTS.md) has three worked examples and one to avoid, under "Plan a course from these examples".

## Write the opening first

Module 0 comes before every lesson. Its first step answers four questions for someone who has just arrived: what the course is for, what the main terms mean, how the lessons lead to the goal, and where the course sits on the path to becoming an AI engineer. Three paragraphs start with fixed words, which `npm test` looks for: **The goal.**, **The main terms.** and **Where this course fits.** Step 1.1 then starts by linking back to it.

The workshop also has a home page, which opens before any step. It shows `course/exercises/README.md` above the outline, and the `subtitle` from `course.json` under the title. Put the same three paragraphs there in short: one sentence, a small table and a numbered list of the path are enough.

[Prompt engineering with local models](https://github.com/IcodeNet/icode-course-prompt-engineering/blob/main/course/exercises/00/README.md) is a complete example.

## Add a module

1. Reserve a block of step IDs for it, with room to grow (for example `20`–`29` for Module 2).
2. Add the module to `modules` in `course/course.json`. Its title starts with its number: `"Module 2 · CI/CD with GitHub Actions"`.
3. Add its steps (below), ending with one recap.

## Add a step

1. Create `course/exercises/NN/` with:
   - `lab.json`: `schemaVersion` 1, `title`, `description`, `"runtime": "python"`, `"entry": "main.py"`, and an optional one-line `task`. The workshop runs `python3 -m pytest -q` in the step's folder, with `course/.venv` first on `PATH`.
   - `testTimeoutSeconds`, an optional field in `lab.json` (not a file), set only when a step's starter or solution needs more than the workshop's default limit, with room to spare. It says how long the step's tests may run before the workshop stops them, as a whole number of seconds from 1 to 600. Without it, a Python step's tests stop after 15 seconds. Measure both the step's starter and its solution, because `npm test` runs both under the same limit and needs the starter to finish as failed, not stopped; then set about twice the slower of the two, rounded up: step 3.1, a secret store read at start-up, runs in up to 11 seconds on a busy computer and sets 30. `npm test` runs every step with its own limit, the one a learner gets. The field needs the engine at commit `a637631` ([Icode Workshop pull request 113](https://github.com/IcodeNet/Icode-workshop/pull/113)) or later, pinned in `course/icode/engine.json`; an older engine ignores it and keeps 15 seconds.
   - `README.md`: `# <title>`, then `## Concept`, `## Theory`, `## Check questions` (3–5 `question` blocks), `## Hands-on` and `## Recap and next`.
   - `problem/main.py`: every function to write raises `NotImplementedError("Not implemented: <name>")`.
   - `problem/test_main.py`: pytest tests that are the specification. They need no network, no key and no money: the model is played by recorded replies or replies made in the test (below).
   - Given data files, when the step needs them: the files of an invented repository (`pilot.json`), a recorded Terraform plan (the JSON of `terraform show -json`), or a recorded cloud or provider answer in the exact shape the service sends, with synthetic ids. Every given JSON file starts with an `_about` note that begins "Invented"; `tests/test_steps.py` checks it.
   - `problem/pytest.ini`: `[pytest]` with `addopts = --tb=short`.
   - `solution/`: the same files, with a passing `main.py`. Every other file is identical to `problem/`; `tests/test_steps.py` checks it.
2. List the step in its module in `course/course.json`, in ascending ID order, before the module's recap.
3. Check questions are fenced `question` blocks of YAML (`prompt`, optional `options`, `answer`, `explanation`, optional `id`). Quote a value that contains `: `, or rephrase it. Prefer the option text as the `answer`, and give each question a stable `id`.

## Play the cloud in a test

Every test plays the cloud, the identity provider and the model; none reaches them, and `tests/conftest.py` fails a repository test that tries.

- **Files the customer's IT team reads** (Dockerfiles, `.dockerignore`, workflows, Compose files) are read as text, given in `main.py` or in a JSON file beside it.
- **Infrastructure** is a recorded Terraform plan: the JSON that `terraform show -json` prints, recorded once against a local emulator ([LocalStack](https://docs.localstack.cloud/) or [Azurite](https://learn.microsoft.com/en-us/azure/storage/common/storage-use-azurite)) with invented names.
- **A cloud API** is played by a recorded answer, or in memory by a library such as moto for AWS, pinned when the module that uses it is written.
- **Sign-in** is played by tokens signed in the test with a key made in the test, and a key set (JWKS) held in memory.
- **A model** is played as course 2 teaches ([step 0.2 of course 2](https://github.com/IcodeNet/icode-course-fde-models/blob/main/course/exercises/02/README.md)): recorded replies behind a client with a fake key.

A lesson that shows a real cloud gives a local emulator as the free way, and a real account only as an extra, in a step marked `paid-optional`.

## Plant bugs

For each mistake a lesson warns about, add a case to `PLANTED` in `tests/test_planted_bugs.py`: the step, the mistake in a few words, a line of the solution's `main.py`, and the buggy line. The test copies the solution, plants the bug and expects the step's own tests to fail on a check of their own, not only to crash. If they pass, the specification has a gap: add a test to the step. List the functions the learner writes in `LEARNER_FUNCTIONS` in `tests/test_steps.py`.

Before review, also check that a junk answer (every learner function returning an empty or constant value) fails, and mutate the solution (flip a comparison, change a constant, drop a condition, delete a line) until no mutation survives the tests.

## Add a recap

Each module ends with exactly one recap step:

- `lab.json` has `"isRecap": true`, `"entry": "notes.md"`, a `task`, and no `testScript`.
- `problem/` and `solution/` each hold only `notes.md`, with the same content.
- `README.md` is titled `# Recap: what we learned` and has `## What each step solved` (the problem, our approach, and what changes in production, per step), `## Check questions` and `## Further reading`, and no `## Hands-on`.

## Mark a paid step

A step that can cost money declares `cost` in `lab.json`, and the workshop shows a notice in its header before anything is created:

```json
"cost": { "kind": "paid-optional", "note": "The live tests use cloud resources that cost money. The offline tests are free.", "link": "Cloud set-up and shutdown" }
```

`kind` is `paid` (the step itself uses paid resources) or `paid-optional` (only its live tests do). The lesson states what is created, how it is charged, how to shut it down and how to verify nothing remains. Set-up and shutdown scripts run as course actions in `course.json`, with a typed confirmation for anything destructive, and an indicator banner shows while resources exist (see the engine's `docs/course-operations.md`). A free course has none of these.

A paid **course** (one sold rather than free) is a separate matter: its repository is private and its `LICENSE` is replaced before anything is published.

## Microsoft Learn boxes (optional)

A step may list up to three Microsoft Learn pages in `learn` in its `lab.json`. `npm run learn:write` renders them as a "Learn alongside" box before the check questions, and `npm run test:tools` checks every list and box.

The box accepts Microsoft material only: pages on `learn.microsoft.com` and repositories in Microsoft's GitHub organisations (`HOSTS` in `course/icode/learn.mjs`). Link any other reading from the lesson text or the recap's Further reading. `RETIRED` in the same file lists retired Learn pages that still answer with status 200; keep it.

## Validate and test

```sh
npm run validate        # structure, manifests and check questions
npm run typecheck       # mypy --strict on each solution's code, then ruff check and ruff format --check
npm test                # starters fail on Not implemented, solutions pass, learner journey
npm run test:tools      # runner script unit tests, then the repository's own pytest
npm run test:browser    # the real workshop UI in a headless browser (npx playwright install chromium, once)
node --test ../scripts/check-links.test.mjs
node ../scripts/check-links.mjs --files exercises/NN/README.md   # links in one lesson
```

From the repository root, with the course's environment:

```sh
course/.venv/bin/python -m pytest       # the repository's own tests: pins, step shape, planted bugs
course/.venv/bin/ruff check .           # lint every starter and solution
course/.venv/bin/ruff format --check .
```

## Publish checklist

- [ ] The README has the course's own title, repository URL, licence, Codespaces badge and mission.
- [ ] No example step remains, and no lesson says "Example step".
- [ ] CI is green on `main`: `verify`, `course` and link health.
- [ ] Every step that can use a paid cloud account or key declares `cost` with `"kind": "paid-optional"`, says what it costs and how to delete what it creates, and its tests pass without it.
- [ ] No test and no CI step reaches a cloud, a registry, an identity provider or a model provider.
- [ ] No secrets, personal data or real customer data; examples use synthetic data.
- [ ] Lessons are in the present tense.
- [ ] The learner review in [`learner-review-rubric.md`](learner-review-rubric.md) passes, with findings fixed or recorded.
- [ ] Free course: the repository is public and keeps the MIT licence. Paid course: the repository is private and carries its commercial licence.
