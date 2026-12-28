# Recap: what we learned

Module 2 turns Module 1's image into a pipeline the firm can trust with its cloud: every change tested, built and scanned the same way, a way into the cloud with no stored key, a person who approves each production release, the tested image promoted by its digest, a way back, and course 5's eval gate in front of every deploy. This recap goes back over each step: the problem, our approach, and what a team does at work.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), which this module puts into practice for the deploying part.

There is no hands-on in this step. `notes.md` is yours to fill in.

## What each step solved

### 2.1 · A workflow that tests and builds

- **The problem.** The image was built by hand, and the pilot's workflow ran actions by tags that can be moved, gave its token every right, and ran a stranger's pull request with the repository's secrets.
- **Our approach.** The workflow read as data: every action pinned by its full commit SHA, read-only permissions at the top and a write only where a step needs it, no `pull_request_target` job that runs the pull request's code, and jobs that test, then build, then scan. PyYAML's `on: True` put back first.
- **In production?** Yes. Teams also let Renovate or Dependabot propose new SHAs, consider a workflow dependency lockfile, run a static checker on every workflow change, and protect `.github/` with code owners, as course 5's step 3.4 does.

### 2.2 · Signing in to the cloud with OIDC

- **The problem.** The pilot deployed with an AWS access key stored in GitHub, which works for anyone who copies it.
- **Our approach.** GitHub's OIDC token, traded for a role whose trust policy names one repository's production environment in full: the audience exactly `sts.amazonaws.com`, the subject `repo:acme-law/intake:environment:production`, no wildcard and no prefix; and Azure's federated credential, which matches exactly.
- **In production?** Yes. One role per environment with only the permissions its deploy needs, trust policies written as code (Module 5's Terraform, coming soon: [course plan](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/docs/course-plan.md)) and checked in CI, and the move to GitHub's numeric-id subjects made before the repository is ever renamed.

### 2.3 · Environments, approvals and promotion

- **The problem.** Anyone who could run the workflow could deploy to production, from any branch, and production ran an image built again, never tested.
- **Our approach.** A production environment with a required reviewer, prevent self-review and protected branches only, read from GitHub's REST answer, and administrators' bypass turned off, which the answer does not show, so it is checked in the environment's settings; one build, promoted by its digest from staging to production, read by the deploy command itself through `env:`, with `build` in each deploy job's own `needs`; one deploy per environment at a time, in a `concurrency` group that rollbacks share; and a deploy record of what went where.
- **In production?** Yes. In a private repository, required reviewers need GitHub Enterprise; teams without it put the approval elsewhere (a change ticket the deploy script checks, say) and record it the same way.

### 2.4 · Rolling back

- **The problem.** The only way back was to build an old commit again: slow, and untested.
- **Our approach.** From the deploy record: what runs now, the latest earlier image that succeeded in the same environment, and a rollback through the same pipeline with that digest, started by a person with typed inputs passed safely to the shell, and checked again inside the lock against what runs and against the record.
- **In production?** Yes, with database changes made in steps the previous image can live with, and the rollback practised before it is needed (Module 6's restore drill, coming soon: [course plan](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/docs/course-plan.md)).

### 2.5 · The eval gate as a job

- **The problem.** Nothing checked that the assistant still read enquiries well before a deploy, and the pilot's gate ran with nothing waiting for it.
- **Our approach.** Course 5's gate as a job that every deploy waits for, no status check function in a deploy's `if:`, no `continue-on-error` on the gate or its steps, a gate step that runs on its own with no `if:`, a run played offline by GitHub's rules, and only a pass for the commit being deployed.
- **In production?** Yes. The gate also runs on every pull request (course 5), and tracing in production (course 5's Module 4) watches what the gate cannot: real enquiries.

## Check questions

```question
id: recap-no-key
prompt: Which part of Module 2 removes the long-lived cloud key from GitHub, and what replaces it?
options:
  - Step 2.1's pins; nothing replaces it
  - Step 2.2's federation; a short-lived token from GitHub that the cloud trusts only for the jobs its trust policy names
  - Step 2.3's environments; an environment secret
answer: Step 2.2's federation; a short-lived token from GitHub that the cloud trusts only for the jobs its trust policy names
explanation: >-
  Environment secrets still hold a secret. Federation leaves nothing to copy, and step 2.3's protection rules decide
  which jobs get the production subject.
```

```question
id: recap-digest
prompt: Steps 2.3, 2.4 and 2.5 each rely on the image's digest. Why the digest and not a tag?
options:
  - Because digests are shorter
  - Because a digest names exactly one image for ever, so the image tested, promoted, recorded and rolled back to is the same one
  - Because registries refuse tags
answer: Because a digest names exactly one image for ever, so the image tested, promoted, recorded and rolled back to is the same one
explanation: >-
  A tag can be pushed again. Evidence about an image (tests, scans, approvals, the eval gate) counts only for the
  exact image it was gathered on.
```

```question
id: recap-pipeline-order
prompt: In your own words, what has to happen, in order, before a change reaches the firm's production service?
answer: >-
  Its tests pass, the image is built once and scanned, course 5's eval gate passes on that commit, the image is
  deployed to staging and succeeds there, a reviewer who did not start the run approves, and only then does the
  production job take the production role by OIDC and deploy the same digest.
explanation: >-
  Each step of Module 2 adds one link to that chain, and each check makes the next one meaningful.
```

## Further reading

- [GitHub Actions: workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) and [secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [Workflow dependency lockfiles](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles) and [Aqua Security on the March 2026 trivy-action compromise](https://www.aquasec.com/blog/trivy-supply-chain-attack-what-you-need-to-know/)
- [GitHub's OIDC reference](https://docs.github.com/en/actions/reference/security/oidc), [AWS: a role for GitHub's OIDC provider](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html#idp_oidc_Create_GitHub) and [Microsoft Entra ID: trusting an external identity provider](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation-create-trust)
- [Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) and [the environments REST API](https://docs.github.com/en/rest/deployments/environments)
- [Expressions: status check functions](https://docs.github.com/en/actions/reference/workflows-and-actions/expressions)
- [Course 1's step 6.8](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/67/README.md), the first CI workflow, and [course 5's step 3.4](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/course/exercises/36/README.md), the gate in GitHub Actions

**Next:** Module 3, coming soon ([course plan](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/docs/course-plan.md)), keeps the service's own secrets, the model key and the database password, in a secret store, rotates them without downtime, and keeps them out of every log.
