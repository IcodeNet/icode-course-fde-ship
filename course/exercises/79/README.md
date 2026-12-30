# Recap: what we learned

**The goal of this step:** go back over the capstone in one place, and over the course it finishes, so that you can explain to a customer, step by step, how an AI service goes from a pilot on an engineer's laptop to a service the customer runs in their own environment.

Module 7 builds the first version of [the law firm client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant), the portfolio project this course has served from its first step: a brief and a data map, a service that reads an enquiry into a form without guessing, its image and pipeline, its key and its readers, its audit log, its infrastructure, its budgets and its handover. Each step applies a module of the course to one service. This recap goes back over each step: the problem, our approach, and what a team does at work.

**Read alongside:** the Forward Deployed newsletter's edition 10, "Handover and hiring" (Tuesday 2 February 2027), as further reading beside [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone).

There is no hands-on in this step. `notes.md` is yours to fill in.

## What each step solved

### 7.1 · The brief and the data map

- **The problem.** Nobody had written down what personal data an enquiry holds or where it goes, and the pilot sent enquiry text abroad.
- **Our approach.** The firm's brief, and a data map with a UK region, a purpose and a retention for every flow, and every item of personal data in the brief mapped.
- **In production?** Yes: the map becomes part of the firm's records of processing and its data protection impact assessment, kept up to date with each change.

### 7.2 · The intake service

- **The problem.** The model tidies names and works out dates, which looks right and breaks the conflict check.
- **Our approach.** The recorded reply read into a Pydantic form; every name exactly and wholly as written; every date backed by the enquiry's own words or listed as missing; conflicts listed for a person, never decided.
- **In production?** Yes, with course 2's SDK calls and course 5's evals on recorded enquiries, so a new model or prompt is measured before it is used.

### 7.3 · The image and the pipeline

- **The problem.** The pilot's deploy could run before its scan.
- **Our approach.** Every stage pinned by digest with a numbered user; every deploy after the tests and the scan; cloud tokens for deploy jobs only; every action pinned by commit.
- **In production?** Yes, with Module 2's environments, approvals and promotion by digest around it.

### 7.4 · Secrets, sign-in and roles

- **The problem.** Every member of staff could read every enquiry.
- **Our approach.** The current model key from the store, or no start; intake officers read new enquiries and fee-earners their own team's, from the token's groups, closed by default.
- **In production?** Yes, with the groups managed in the firm's directory and reviewed, and every refusal visible in the logs.

### 7.5 · The audit log

- **The problem.** The pilot recorded views and missed exports.
- **Our approach.** One chained entry per enquiry for every view, export and change, and the log checked against the service's own request log.
- **In production?** Yes, with the log's latest hash anchored outside the service, as step 4.5 does, and the comparison run daily.

### 7.6 · The infrastructure

- **The problem.** The pilot's model ran in Sweden Central with a Global deployment.
- **Our approach.** Every resource in a UK region, a model type that processes in the geography with a recorded check of its model, nothing public, the allow-list exactly three hosts, documents deleted after 30 days.
- **In production?** Yes, in CI on every plan, with the cloud's own policies refusing the same things.

### 7.7 · Cost and alerts

- **The problem.** A budget below the estimate warns every month; one owned by the engineer warns nobody.
- **Our approach.** Each budget at least the estimate with 20% to spare, rounded up, with an owner at the firm and a forecast alert.
- **In production?** Yes, with the estimate refreshed from the real bill after the first months.

### 7.8 · Handover

- **The problem.** A runbook written before the pipeline changed fails in the first incident.
- **Our approach.** Every pipeline command checked against the workflows' inputs now; a checklist closed only when the drill met its targets and the firm owns and has run everything.
- **In production?** Yes, with the check in the pipeline's own CI and the checklist signed by the firm's IT provider.

## Check questions

```question
id: recap-guess
prompt: Steps 7.2 and 7.1 both refuse something that looks reasonable. Which pair is the same idea?
options:
  - A guessed date in the form, and a flow with no retention in the map
  - A pinned image, and a numbered user
  - A forecast alert, and an actual alert
answer: A guessed date in the form, and a flow with no retention in the map
explanation: >-
  Both refuse an answer nobody gave: the client did not give the date, and nobody decided how long the data is kept.
```

```question
id: recap-step
prompt: Which two steps of the capstone keep the handover true after it has happened?
options:
  - 7.1 and 7.2
  - 7.5 and 7.8, because the audit log is compared daily and the runbook is checked against the pipeline on every change
  - 7.3 and 7.7
answer: 7.5 and 7.8, because the audit log is compared daily and the runbook is checked against the pipeline on every change
explanation: >-
  A handover is kept by checks that keep running, not by the day it was signed.
```

```question
id: recap-course
prompt: In your own words, what is the difference between the pilot this course started with and the service it ends with?
answer: >-
  The pilot worked on one laptop, with a key in a file, an open port and data going wherever the defaults sent it. The
  service runs in the firm's own accounts, in the UK, built and deployed by a pipeline that signs in without a stored
  key, with staff signed in by role, every view recorded, a budget the firm watches and a runbook its own people have
  used. Every one of those is checked by a test before it can change.
explanation: >-
  That is what it means to ship in the customer's environment.
```

## Further reading

- [The law firm client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant), the portfolio project this capstone starts
- [Course 2, Calling frontier models in production](https://github.com/IcodeNet/icode-course-fde-models), for the model calls behind step 7.2, and [course 5, Eval gates and production monitoring](https://github.com/IcodeNet/icode-course-fde-evals), for measuring them
- [Microsoft's model table](https://learn.microsoft.com/en-us/azure/ai-foundry/foundry-models/concepts/models-sold-directly-by-azure), where step 7.6's recorded check is made
- [Course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone), which runs a whole engagement around a service like this one

**Next:** [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone), the last course of the forward deployed AI engineer track, runs a whole engagement from the first meeting to the handover pack.
