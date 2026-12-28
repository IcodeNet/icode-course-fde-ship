# An image the IT team accepts

## Concept

Module 0 left the firm's IT manager with a list: the pilot's Dockerfile has six findings of five kinds, and its repository has already shared its secrets. A list of what is wrong does not give the firm an image it can run. This step writes the Dockerfile for the intake service, the one that the firm's IT team accepts, and then checks the image it builds, because a recipe that looks right can still produce an image that is too big, runs as the wrong user or carries a key. Everything this module builds becomes part of the [client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant), the course's portfolio project.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), on what changes between a pilot and a service a customer runs.

## Theory

**Two stages: build here, run there.** Installing Python packages needs pip, its cache and sometimes compilers. Running the service needs none of them, and everything in an image is something to scan, patch and explain. A [multi-stage build](https://docs.docker.com/build/building/multi-stage/) installs the packages in a first stage, named `build`, and copies only the result into a second, final stage. Only the final stage becomes the image, so the lock file, pip's cache and anything else the build needed (compilers, build tools) stay behind. One thing does not: `python:3.12-slim` itself ships pip, so it would be in the final stage too, and the scanner of step 1.4 would report pip's flaws in an image that never runs pip. The final stage removes it, as root, before `USER`. That hides pip rather than deleting it: the removal is a new layer, so the scanner no longer reports it, but its files are still in the base image's layer and the image is no smaller, and `python -m ensurepip` could put it back from the wheel Python keeps. A distroless base image (one with only the runtime, and no package manager or shell) leaves it out from the start.

**Pinned by digest.** Step 0.1 accepted any tag other than `latest`. Production goes further: both stages start `FROM python:3.12-slim@sha256:…`, so the tag says which series you meant and the digest says which exact image you tested. A digest is a hash of the image's contents, so it can only ever name one image. When the base image is updated, the digest in the Dockerfile changes in a reviewed pull request, and nothing changes without one.

**Hashes for packages too.** `pip install --require-hashes -r requirements.lock` refuses any package whose file does not match the hash in the lock file ([pip's secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/)). The image needs a lock file of its own: the service's runtime packages (FastAPI, uvicorn, pydantic-settings, httpx), not the course's, which also pins pytest, mypy, ruff and uv for the tests. `requirements.in`, given in this step, lists them; `uv pip compile requirements.in --generate-hashes --python-version 3.12 -o requirements.lock` makes the lock file with every package's hash, the same way the course's own lock file is made.

**A user, created before the files, that cannot change its own code.** The final stage creates a system user with a fixed number (a UID, user id, here 10001) and runs as it with `USER 10001`. A number rather than a name lets a platform check, without looking inside the image, that it does not run as root (UID 0). The code is copied without `--chown`, so it belongs to root and the service can read it but not change it: a flaw in the service cannot rewrite the service.

**Listening where the platform can reach it.** The final command is uvicorn with `--host 0.0.0.0` and the port the platform expects, as step 0.1 taught. `EXPOSE` records that port in the image, so a platform and a reviewer can read it.

**Check the image, not only the recipe.** `docker image inspect` prints what an image really is ([its reference](https://docs.docker.com/reference/cli/docker/image/inspect/)): its `Size` in bytes, and a `Config` with its `User`, its environment (`Env`) and its `ExposedPorts`. A base image can add environment variables, and an image built by hand can differ from the Dockerfile in the repository, so the check reads the image itself. A secret in `Env` is named by its setting's name (one ending in `KEY`, `TOKEN`, `SECRET` or `PASSWORD`, as in Module 0) or by a password inside a URL, such as `INTAKE_DATABASE_URL=postgresql://intake:<password>@db/intake`, whatever the setting is called, the same rule step 1.5 uses; the line names the setting, never its value. Docker counts a megabyte as 1,000,000 bytes, and so does this step; the budget the firm agreed is 250 MB for the intake image.

## Check questions

```question
id: why-two-stages
prompt: Why does the intake image install its packages in a build stage and copy them into a second stage?
options:
  - Because Docker cannot run pip in the final stage
  - So that the lock file, pip's cache and the build's tools stay behind, and the image the firm runs is smaller and has less to patch
  - So that pip can never be in the final image, whatever the base image holds
answer: So that the lock file, pip's cache and the build's tools stay behind, and the image the firm runs is smaller and has less to patch
explanation: >-
  Only the last stage becomes the image. Everything needed only to build stays behind in the build stage. The base
  image's own pip is in both stages, which is why the final stage removes it. So the
  image holds the service and what it needs to run, and nothing else to scan or explain.
```

```question
id: uid-not-name
prompt: Why does the Dockerfile say USER 10001 and not USER app?
options:
  - Because names are not allowed in USER
  - Because a number lets the platform and a reviewer see that the image does not run as root without looking inside it
  - Because the number makes the image smaller
answer: Because a number lets the platform and a reviewer see that the image does not run as root without looking inside it
explanation: >-
  A name means whatever the image's /etc/passwd says it means. A number other than 0 is not root, wherever it is read,
  and platforms that refuse root containers check that number.
```

```question
id: code-owned-by-root
prompt: The code is copied without --chown, so root owns it. What does that protect against?
options:
  - Nothing; it only changes how ls shows the files
  - A flaw in the service that lets an attacker write files cannot change the service's own code
  - It stops the service from reading its code
answer: A flaw in the service that lets an attacker write files cannot change the service's own code
explanation: >-
  The service runs as user 10001, which can read files owned by root but not write them. Code the service owned
  could be rewritten by the service.
```

```question
id: inspect-after-build
prompt: The Dockerfile passes step 0.1's review. Why check docker image inspect as well?
answer: >-
  Because the image is what runs, and it can differ from the recipe: the base image adds its own settings, someone
  may have built it by hand or from another branch, and only the built image has a size. Inspect shows the user, the
  environment, the ports and the size of the image itself.
explanation: >-
  A review of the recipe and a check of the result catch different mistakes. Module 2 runs both in the pipeline on
  every build.
```

## Hands-on

`main.py` holds `ImageSpec`, what the image is built from, with rules that refuse a spec that cannot be right (user 0, a port under 1024, a malformed digest, the tag `latest`), and `INTAKE`, the intake service's spec. `review.py` is step 0.1's Dockerfile review, given so the tests can check your Dockerfile with it. `requirements.in` lists the service's runtime packages, from which the image's lock file is made. Write three functions, and read `test_main.py` first:

- `render_dockerfile(spec)` returns the Dockerfile in its docstring, exactly: two stages, both pinned by digest.
- `render_dockerignore(extra)` returns the `.dockerignore`: the course's lines first, so `.env` stays out and `.env.example` is let back in, then any extra lines once each.
- `image_problems(inspect, spec, budget_mb)` reads a recorded `docker image inspect` and names what is wrong with the image: its size, its user, a secret in its environment, its port.

Press **Run tests**. Red at the start is normal. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/10`), as in step 0.1: it prints the Dockerfile, step 0.1's verdict on it, and the problems of the pilot's image and of the intake image.

**If you have Docker (optional).** Save the printed Dockerfile in a folder with an `intake/` package and the runtime lock file made from `requirements.in` (above), then `docker build -t acme-law/intake:dev .` and `docker image inspect acme-law/intake:dev` show the same fields the tests read. The digest in `INTAKE` is invented, so put the real digest of `python:3.12-slim` in its place first: `docker buildx imagetools inspect python:3.12-slim` prints it. No test needs Docker.

## Recap and next

You can write a two-stage Dockerfile pinned by digest, with hashes for every package, a user that is not root and code it cannot change, and check the built image's size, user, environment and port. **Next:** step 1.2. The image is the same in every environment; what changes is its settings, and the service must refuse to start when they are wrong.
