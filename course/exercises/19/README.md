# Recap: what we learned

Module 1 turns the pilot into a container the firm's IT team can run: an image they accept, settings checked before it serves anyone, probes the platform can trust, a known list of what is inside, and a stack an engineer can start on a laptop. This recap goes back over each step: the problem, our approach, and what a team does at work.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), which this module puts into practice for the deploying part.

There is no hands-on in this step. `notes.md` is yours to fill in.

## What each step solved

### 1.1 · An image the IT team accepts

- **The problem.** A list of what was wrong with the pilot's Dockerfile, and no Dockerfile the firm could run; and no way to see what a built image really holds.
- **Our approach.** Two stages, both pinned by digest, the runtime packages installed with their hashes in the build stage only, the base image's own pip removed from the final stage, a numbered user created before the files, code owned by root, uvicorn on `0.0.0.0`; checked by step 0.1's review. Then `docker image inspect` read for size, user, environment and port.
- **In production?** Yes. Teams also build for the platform's processor type, sign the image, and let a bot such as Renovate propose each new base digest; Module 2 runs the build and both checks in the pipeline.

### 1.2 · Settings checked at start-up

- **The problem.** Settings read wherever the code needed them, so a missing one failed the first client, and a production copy ran outside the UK with debug logs.
- **Our approach.** Every setting read once with pydantic-settings, and the service refuses to start with every reason, by variable name and never by value: validation errors, a list that is not JSON, and the firm's rules for staging and production.
- **In production?** Yes. The secrets come from a secret store rather than plain environment variables (Module 3), and the same rules run in CI against each environment's configuration before a deployment.

### 1.3 · Health, readiness and a clean stop

- **The problem.** The platform could not tell a live container from a ready one, and a deployment dropped the enquiries in flight.
- **Our approach.** Liveness that only says the process is alive; readiness that runs every check at once with a time limit, names what failed, and looks at draining again after its checks; a drain, started from inside the container by `POST /drain`, that answers 503 on readiness and keeps serving while it waits for the work in flight up to a deadline.
- **In production?** Yes. On Kubernetes the drain starts before uvicorn's own shutdown, which stops listening first and runs the app's shutdown code last: from an `exec` preStop hook that calls `POST /drain`, which serves through a settle time and the work in flight. ECS needs no hook: it takes the task out of its load balancer before SIGTERM, and the deregistration delay lets open requests end. Azure Container Apps sends SIGTERM with no hook first; there uvicorn's `--timeout-lame-duck` keeps accepting connections for a few seconds, a separate mechanism from the drain, with readiness still 200. The grace period covers all of it plus `--timeout-graceful-shutdown`, which has no limit unless it is set: with a 20-second drain and `--timeout-graceful-shutdown 5`, `terminationGracePeriodSeconds: 35` leaves a 10-second margin. The probe paths, intervals and grace period are set in the platform's configuration (Module 5's Terraform).

### 1.4 · What is inside the image

- **The problem.** Nobody knew which of the image's packages had known flaws, which licences it shipped, or who had agreed to the exceptions.
- **Our approach.** A scanner's report read into flaws; serious flaws with a fix block the build, those with no fix are watched, waivers need an owner and an end date; an SBOM checked against the licences the firm agreed.
- **In production?** Yes, on every build and again on a schedule, because new flaws are published about old packages. Module 2 adds the scan to the pipeline.

### 1.5 · A local stack to run it with

- **The problem.** The pilot's Compose file opened the database to the network, held its password, and started the service before the database answered.
- **Our approach.** A check of the file as data: loopback-only ports, secrets by reference (a default counts as written), pinned images, dependencies waited for until healthy, with a healthcheck that runs, and one-shot jobs waited for until they complete.
- **In production?** The production stack is the platform's, not Compose; the local stack is for engineers and for the customer's team after the handover.

## Check questions

```question
id: recap-same-image
prompt: Staging and production run the same image. What differs between them, and where is it checked?
options:
  - The code, checked by the tests
  - The settings, read from the environment and checked against the firm's rules at start-up
  - Nothing at all
answer: The settings, read from the environment and checked against the firm's rules at start-up
explanation: >-
  One image tested once is promoted from staging to production. Only its settings change, and step 1.2 refuses to
  start with settings that break the rules for that environment.
```

```question
id: recap-readiness-or-liveness
prompt: The database is down for two minutes. Which probe fails, and what does the platform do?
options:
  - Liveness fails, and the platform restarts every container
  - Readiness fails, and the platform stops sending traffic until the database answers again
answer: Readiness fails, and the platform stops sending traffic until the database answers again
explanation: >-
  Liveness stays 200 because the process is fine. Restarting would not bring the database back, and would drop the
  work in flight.
```

```question
id: recap-two-checks
prompt: In your own words, why does Module 1 check both the Dockerfile and the built image?
answer: >-
  The Dockerfile is the recipe, reviewed before it is built; the image is what runs. The base image adds settings, a
  build can come from another branch, and size and real contents only exist once it is built, so each check finds
  mistakes the other cannot.
explanation: >-
  Step 0.1's review and step 1.1's inspect check, then step 1.4's scan, each look at a different stage of the same
  image.
```

## Further reading

- [Multi-stage builds](https://docs.docker.com/build/building/multi-stage/) and [docker image inspect](https://docs.docker.com/reference/cli/docker/image/inspect/)
- [pip's secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/), installing with hashes
- [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) and [the twelve-factor app on configuration](https://12factor.net/config)
- [Health probes in Azure Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/health-probes) and [Kubernetes' liveness, readiness and startup probes](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/)
- [Trivy](https://trivy.dev/), [CycloneDX](https://cyclonedx.org/) and [the SPDX licence list](https://spdx.org/licenses/)
- [The Compose file reference](https://docs.docker.com/reference/compose-file/) and [LocalStack](https://docs.localstack.cloud/)
- [Course 1, Module 5: Serving it](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/50/README.md), the FastAPI service this module ships

**Next:** Module 2 builds, scans and deploys the image in a GitHub Actions pipeline, signs in to the cloud with OIDC instead of a stored key, and promotes the tested image from staging to production.
