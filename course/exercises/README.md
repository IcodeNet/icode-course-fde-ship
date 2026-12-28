A pilot runs on the engineer's laptop, with a key in a file and an open port. A law firm's client data cannot go there. This course teaches how to ship an AI service where the customer runs things, in Python, for an invented firm of solicitors, with every test offline and at no cost.

**The goal.** Run an AI service in the customer's environment the way production teams do: a container image the customer's IT team accepts, CI/CD (a pipeline that tests, builds and releases every change) in GitHub Actions, secrets in a secret store, sign-in through the firm's own identity provider with OAuth and OIDC, network limits, client data kept in the UK, an audit log, cost alerts, and a handover the firm's team can run. We build the [client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant) for an invented law firm, because a firm cannot send client data to a service it does not control.

**The main terms.**

| Term | The question it answers |
|---|---|
| Container image and Dockerfile | What exactly do we ship, and how is it built? |
| CI/CD | How is every change tested, built and released, without anyone's laptop? |
| Secret and secret store | Where do keys and passwords live, if not in the code? |
| OAuth and OIDC | Who is asking, and what may they do? |
| Network limits | Who can reach the service, and what can it reach? |
| Data residency | Where is client data stored and processed? |
| Audit log | Who saw or changed what, and when? |
| Cost alert | Who hears about the bill before it is spent? |
| Handover | Can the customer's team run it without us? |

**Where this course fits.** It is course 7 of the forward deployed AI engineer track, after [course 6, Data pipelines for AI](https://github.com/IcodeNet/icode-course-fde-data), and it builds on [Production Python for AI engineers](https://github.com/IcodeNet/icode-course-fde-python). [Course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone) comes next.

**What is ready:** Module 0, the opening: a review of the pilot's Dockerfile, and a scan of the secrets its repository has already shared; and Module 1, a container the customer can run: the image, settings checked at start-up, health and readiness with a clean stop, a gate on what is inside the image, and a local stack; and Module 2, CI/CD with GitHub Actions: a workflow that tests, builds and scans, sign-in to the cloud with OIDC and no stored key, environments with approvals and promotion by digest, rolling back, and course 5's eval gate before every deploy; and Module 3, secrets and configuration: a secret store read at start-up, rotation without downtime, nothing secret in a log, and secret scanning over every commit of a pull request; and Module 4, sign-in with OAuth and OIDC: tokens checked against the firm's identity provider with its keys kept up to date, roles and 403, the browser's sign-in with PKCE, one service calling another with its own token, and an audit log nobody can quietly change; and Module 5, network limits and data residency: a Terraform plan read before anything is created, every resource and copy in the UK, a private network, what the service may reach, and encryption with the firm's own key and retention; and Module 6, cost alerts and handover: an estimate in pounds, a budget in each cloud with an early warning to the firm, alert rules tested on recorded months, a runbook checked against the pipeline, and a restore drill and handover; and Module 7, the capstone: the acme-law client intake assistant, from its brief and data map to its handover, the first version of [the portfolio project](https://github.com/IcodeNet/icode-law-intake-assistant).

**Before you start:** you need course 1, or the same skills, and Python 3.12 or later from [python.org](https://www.python.org/downloads/) (`python3 --version` checks it). `npm run setup` installs the course's tools into its own environment, and `npm run doctor` checks them. No cloud account, no Docker and no API key is needed. Step 0.1, **Start here**, explains everything in full.

**Optional, free: Docker.** [Docker Engine](https://docs.docker.com/engine/install/) or [Podman](https://podman.io/docs/installation) lets you build and run the images yourself from Module 1. No test needs it.

**Optional, free: Terraform.** [Terraform](https://developer.hashicorp.com/terraform/install) lets you make the plans of Module 5 yourself; `terraform -help` checks it. No test needs it: the tests read recorded plans.

**Not sure what is set up?** Run `npm run help` in the `course` folder. It shows what is done, explains each step and gives the next command. It changes nothing.

**New to Icode Workshop?** Watch the [short video](https://cdn.jsdelivr.net/gh/IcodeNet/Icode-workshop@bd0797be1fec09676fd2e42664b6fc4026d1062d/docs/video/workshop-how-it-works-90s.mp4) (1 minute 24 seconds).
