# The image and the pipeline

**The goal of this step:** apply Modules 1 and 2 to [the client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant): an image whose every stage is pinned by digest and runs as a numbered user, and a pipeline in which no deploy can run before the tests and the image's scan, only the deploy jobs can ask for a cloud token, and every action is pinned, so that what reaches the firm's account is exactly what was tested and scanned.

## Concept

Step 7.2 builds the service. It now has to reach the firm's cloud the way [Module 1](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/10/README.md) and [Module 2](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/20/README.md) describe. The pilot's pipeline did build and scan its image, but its deploy job waited only for the build. The scan ran beside the deploy, so a serious flaw was reported after the image was already live.

## Theory

**The image.** `image_problems` asks the two things of the Dockerfile that the IT team refused in step 0.1 and step 1.1 fixed. Every `FROM` ends with a whole digest, `@sha256:` and 64 hex digits: a tag such as `latest` can point at another image tomorrow, and a digest cannot. And the final stage runs as a **numbered** user that is not 0 (root): a platform that refuses to run containers as root can check a number, not a name. A `USER` in an earlier stage does not count, because each `FROM` starts again. The check reads one line at a time; step 0.1 reads continued lines and much more, and the capstone's Dockerfile has none.

**The pipeline.** A job runs as soon as the jobs it `needs` have finished, so the order of a pipeline is its `needs`, not the order the jobs are written in. `upstream` follows them through other jobs, as [step 2.1](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/20/README.md) does. `pipeline_problems` then asks:

- each **deploy job**, a job with an `environment` (step 2.3), waits for both `test` and `scan`, directly or through staging. A deploy that waits for `build` alone can run before the scan, which is the pilot's mistake.
- only a deploy job has `id-token: write`, the permission that lets a job ask GitHub for the token it signs in to the cloud with ([step 2.2](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/22/README.md)). Given at the top of the workflow, it reaches every job, including ones that run code from a pull request. GitHub's shorthand `permissions: write-all` gives every permission write access, `id-token` included, so `can_ask_for_token`, given, counts it as `id-token: write`, at the top or on a job.
- every action is pinned by its full 40-character commit SHA, or is local (`./`): a tag can be moved by whoever controls the action's repository.

The check reads the shape of the workflow, not its commands: that the deploy passes the build's digest, and that the scan's gate can fail the job, are steps 2.3 and 1.4's checks.

## Check questions

```question
id: deploy-before-scan
prompt: The deploy job says needs [build]. The scan job says needs [build]. What can happen?
options:
  - Nothing; jobs run in the order written
  - The deploy and the scan start together after the build, so an image with a serious flaw can go live before the scan fails
  - GitHub runs the scan first because it is a security job
answer: The deploy and the scan start together after the build, so an image with a serious flaw can go live before the scan fails
explanation: >-
  Order comes from needs. The deploy must need the scan, directly or through another job.
```

```question
id: id-token
prompt: Why is id-token write refused at the top of the workflow?
options:
  - Because GitHub does not allow it there
  - Because it gives every job the right to ask for a cloud token, not only the jobs that deploy
  - Because it slows the pipeline down
answer: Because it gives every job the right to ask for a cloud token, not only the jobs that deploy
explanation: >-
  Step 2.2's trust policy limits which job the cloud trusts; least permission keeps the other jobs from asking at all.
```

```question
id: numbered-user
prompt: In your own words, why does the final stage need a numbered user, not just a user called intake?
answer: >-
  A container platform that refuses to run as root checks the user's number, and a name means nothing to it until the
  image's own files are read. A number other than 0 can be checked before the container starts.
explanation: >-
  Step 1.1 creates user 10001 before the files are copied, for the same reason.
```

## Hands-on

`main.py` gives you `DIGEST`, `COMMIT`, `BEFORE_DEPLOY`, `read`, `read_workflow`, `can_ask_for_token` and `demo()`, and `Dockerfile`, `Dockerfile-pilot`, `ci.yml` and `ci-pilot.yml`. Write three functions, and read `test_main.py` first:

- `image_problems(dockerfile)`: every stage pinned by digest, and a numbered user that is not root.
- `upstream(jobs, job)`: every job one job waits for.
- `pipeline_problems(workflow)`: deploys after the tests and the scan, cloud tokens for deploys only, actions pinned.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/72`): the intake assistant passes, and the pilot is refused.

## Recap and next

What reaches the firm's account is tested, scanned and pinned. **Next:** step 7.4 gives the running service its model key from the secret store, and decides who may read which enquiry.
