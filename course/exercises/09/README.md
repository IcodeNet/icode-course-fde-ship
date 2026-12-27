# Recap: what we learned

Module 0 sets the goal of the course and shows the gap it closes: a pilot that works on a laptop is not yet a service a law firm can run. This recap goes back over each step: the problem, our approach, and what a team does at work.

There is no hands-on in this step. `notes.md` is yours to fill in.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), which this module's two steps put into practice.

## What each step solved

### 0.1 · Start here: the goal, the terms and the path

- **The problem.** The words around shipping a service (container image, CI/CD, secret, OAuth, OIDC, network limits, data residency, audit log, cost alert, handover) are easy to mix up, and the pilot's Dockerfile was written for a laptop: a base image with no version, secrets in `ENV` and `ARG`, the whole folder copied with its `.env` file, a service that listens only inside its container, and root.
- **Our approach.** One table of terms with an example of each, and how they differ: a secret reaches a system, a token proves who is asking; network limits say who can reach the service, sign-in says who may use it. A review of the Dockerfile that reads it the way Docker does (continued lines, stages, the last matching `.dockerignore` line, the last `--host`, the last `USER`) and names each problem by its line.
- **In production?** Yes, and more. A real review also scans the built image for known flaws in its packages and checks the base image's licence and maintainer; Module 1 adds both. Teams often run a Dockerfile linter such as [Hadolint](https://github.com/hadolint/hadolint) in CI, which checks many more rules than these five.

### 0.2 · The pilot's secrets

- **The problem.** The pilot's repository had shared four secrets in four ways: a committed `.env` file, a key written in code, a password inside a database URL, and an AWS access key ID in a workflow, the public half of a long-lived key that has to be deactivated and replaced. Deleting them in a new commit would not help, because git keeps every version.
- **Our approach.** A scan that finds each kind by its shape and by its setting's name, leaves placeholders, references and code that reads a secret alone, and reports every finding by path and line without repeating it, with the same instruction each time: change it at the service that issued it, then remove it. It names what it cannot see: secrets split across lines, encoded, or in git history.
- **In production?** Yes, as the first deliverable before a deployment: a list of every secret to rotate, agreed with the customer's security team. A real scan also reads the whole git history, not only the latest files, and runs on every push; Module 3 adds it to CI, and Module 2 removes the stored cloud key altogether.

## Check questions

```question
id: recap-which-first
prompt: The firm asks which to fix first, the Dockerfile's problems or the pilot's secrets. What do you say?
options:
  - The Dockerfile, because it is what gets deployed
  - The secrets, because they are already shared and must be rotated whatever the Dockerfile looks like
answer: The secrets, because they are already shared and must be rotated whatever the Dockerfile looks like
explanation: >-
  A Dockerfile can be fixed before it is used. A secret that has been committed is already out, so it is changed at its
  source first. The fixed Dockerfile then keeps the new secrets out of the image.
```

```question
id: recap-env-in-image
prompt: Step 0.1 found MODEL_API_KEY in an ENV line, and step 0.2 found it in a committed .env file. Where does the key belong?
options:
  - In the image, so the container always has it
  - In a secret store, read by the service when it starts, and never in the repository or the image
answer: In a secret store, read by the service when it starts, and never in the repository or the image
explanation: >-
  The image and the repository are copied to many places and kept for a long time. A secret store keeps one copy, says
  who may read it and lets you rotate it. Module 3 builds this; Module 1 reads settings from the environment at start-up.
```

```question
id: recap-explain
prompt: In your own words, explain to the firm's IT manager why the pilot is not ready for client data.
answer: >-
  It runs as root from an unpinned image, with a key baked in that anyone who pulls the image can read, and its keys and
  database password are already in the repository. Nobody signs in to it, nothing says where the data goes, and only
  the engineer knows how to run it. Each of those is a module of this course.
explanation: >-
  The answer is a list of risks the IT manager can check, each with the part of the course that fixes it, not a promise
  that it is fine.
```

## Further reading

- [Dockerfile reference](https://docs.docker.com/reference/dockerfile/) and [Docker's build best practices](https://docs.docker.com/build/building/best-practices/)
- [Build secrets in Docker](https://docs.docker.com/build/building/secrets/), the safe way to give a build a secret
- [uvicorn's settings](https://uvicorn.dev/settings/), including `--host` and its default
- [FastAPI in containers](https://fastapi.tiangolo.com/deployment/docker/), FastAPI's own guide to a Docker image
- [Removing sensitive data from a repository](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository), GitHub's guide
- [OWASP Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
- [Course 1, step 2.3: settings and secrets from the environment](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/24/README.md), which this course builds on

**Next:** Module 1 builds the intake service's container image properly: pinned, small, not root, with its settings read and checked at start-up, health checks the platform can call, a scan of its packages, and a local stack to run it with.
