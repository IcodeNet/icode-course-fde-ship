# A local stack to run it with

## Concept

Steps 1.1 to 1.4 made one container the IT team accepts. The intake service does not run alone: it needs its database, and in the cloud it reads its secrets from a store and keeps files in object storage. An engineer who joins the firm's team needs all of that on a laptop, started with one command. The pilot had a Compose file for it, and it published the database to every network the laptop was on, wrote the database password into the file, and started the service before the database could answer. This step checks a Compose file as data before anyone runs it.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**Compose describes a stack.** A [Compose file](https://docs.docker.com/reference/compose-file/) lists **services**, each a container: the intake service (built from step 1.1's Dockerfile), PostgreSQL, and [LocalStack](https://docs.localstack.cloud/), a free local emulator that answers like AWS's Secrets Manager and S3 (its object storage). `docker compose up --wait` starts them all and waits until they are healthy. Module 3 keeps the service's secrets in Secrets Manager, which LocalStack can play on a laptop.

**Publish to this computer only.** `ports` publishes a container's port on the laptop. The short form is `[HOST:]HOST_PORT:CONTAINER_PORT`; with no host, Compose binds the port to every address the laptop has, so anyone on the same café or office Wi-Fi can reach the database on 5432, PostgreSQL's port, ([Compose's ports](https://docs.docker.com/reference/compose-file/services/#ports)). With only a container port (`5432`) it also picks a host port at random. `127.0.0.1:5432:5432` binds it to the loopback address, which only this computer can reach; `[::1]` is IPv6's loopback. The long form says the same with `host_ip`.

**Secrets by reference.** A Compose file is committed, so a value written into it is shared with everyone who clones the repository, as step 0.2 showed. A value written `${POSTGRES_PASSWORD}` is a reference, filled in from the shell when Compose runs ([interpolation](https://docs.docker.com/reference/compose-file/interpolation/)), and `${NAME:?message}` refuses to start, with the message, when it is not set. A default, `${NAME:-value}`, is different: its value is written in the file and used whenever the shell has none, so for a secret it counts as written. In the list form, a name alone (`- INTAKE_DATABASE_URL`) passes the shell's value through and writes none. A setting's name is not the only sign of a secret: `INTAKE_DATABASE_URL: postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example/intake` has a password inside its URL, so the check counts any value with a password in a URL as written too, whatever the setting is called. A reference inside such a URL is read whole before the URL is split: in `postgresql://${DB_USER:?set it}:<password>@…`, the `:` and `?` belong to the reference, so the password after it is still found, and `${DB_PASSWORD:?set it}suffix` is a reference with text after it, so it counts as written; `$$`, Compose's way to write one `$`, is read as one character, so a `{` after it hides nothing. A URL with nothing between `:` and `@` has no password written, so it is not counted. It looks at every URL in a value, not only the first, and reads only the part before a URL's path, query (`?`) and fragment (`#`), so `https://login.acme-law.example?next=intake:start@home` holds no password.

**Wait until it is ready, not until it has started.** `depends_on: [db]` only waits for the database's container to start, which is seconds before PostgreSQL accepts connections, so the service's start-up check from step 1.2 or its readiness from step 1.3 fails for nothing. `depends_on: {db: {condition: service_healthy}}` waits for the database's `healthcheck` to pass ([depends_on](https://docs.docker.com/reference/compose-file/services/#depends_on)); without a healthcheck, Compose cannot meet that condition, and `docker compose up` stops at once with an error that the container has no healthcheck configured. A disabled healthcheck (`disable: true`, or a `test` of `["NONE"]`) counts as none. A migration job that runs once and exits uses `service_completed_successfully` instead, which waits for it to finish and needs no healthcheck.

**Pinned here too.** `postgres:latest` on one laptop and on another can be different major versions. The stack names a series, such as `postgres:17.6`, as step 0.1 asked of a Dockerfile.

## Check questions

```question
id: port-every-network
prompt: The pilot's Compose file publishes the database as "5432". Who can reach it?
options:
  - Only this computer
  - Anyone who can reach any address of this computer, on a host port Compose picks at random
  - Nobody, because no host port is given
answer: Anyone who can reach any address of this computer, on a host port Compose picks at random
explanation: >-
  With no host, Compose binds to every address, including the Wi-Fi one. 127.0.0.1:5432:5432 keeps it on this
  computer.
```

```question
id: reference-not-value
prompt: Which line keeps the database password out of the Compose file?
options:
  - "POSTGRES_PASSWORD: acme-demo-not-a-real-password"
  - "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set it in your shell}"
answer: "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set it in your shell}"
explanation: >-
  The reference is filled in from the shell when Compose runs, and refuses to start with the message when it is not
  set. The file itself holds no secret.
```

```question
id: started-not-ready
prompt: Why is depends_on with condition service_healthy better than depends_on as a plain list?
options:
  - It starts the stack faster
  - It waits until the database answers its healthcheck, not just until its container has started
  - It restarts the database when it fails
answer: It waits until the database answers its healthcheck, not just until its container has started
explanation: >-
  A started container is not a ready database. Waiting for health means the intake service's own start-up checks see
  the database they need.
```

```question
id: why-local-stack
prompt: In your own words, why does a forward deployed engineer leave a checked Compose file in the customer's repository?
answer: >-
  So that the customer's own engineers can run the whole service on a laptop with one command, the same way every
  time, without asking us, and without leaking a password or opening a database to their network.
explanation: >-
  A local stack is part of the handover. Module 6's runbook starts from it.
```

## Hands-on

`main.py` gives you `load_compose`, which reads a Compose file beside it, `LOOPBACK` and `SECRET_WORDS`. `compose.yml` is the course's stack (the intake service, PostgreSQL and LocalStack), and `compose-pilot.yml` is the pilot's. Write four functions, and read `test_main.py` first:

- `published_host(port)` says which address a published port is bound to, in the short or the long form, or `None` for every address.
- `port_problems(service, ports)` names each port that is not bound to a loopback address.
- `environment_problems(service, environment)` names each secret written into the file, in the mapping or the list form.
- `compose_problems(compose)` checks every service: its image, its ports, its environment and what it waits for.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/18`): the pilot's stack has six problems, and the course's stack none.

**If you have Docker (optional).** With step 1.1's Dockerfile, its runtime lock file (made from step 1.1's `requirements.in`) and an `intake/` package beside `compose.yml`, set `POSTGRES_PASSWORD`, `INTAKE_DATABASE_URL` and `INTAKE_MODEL_API_KEY` in your shell to invented values, then run `docker compose up --build --wait`: `--build` builds the intake image again from the Dockerfile, rather than starting an older `acme-law/intake:dev` left by step 1.1's own build. LocalStack's own guide explains its images and limits. No test needs Docker.

## Recap and next

You can check a Compose stack before it runs: ports on this computer only, secrets by reference, pinned images, and services that wait until what they need is healthy. **Next:** the Module 1 recap.
