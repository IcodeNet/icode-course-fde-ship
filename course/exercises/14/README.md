# Health, readiness and a clean stop

## Concept

Step 1.2 made the service refuse to start with bad settings. Once it has started, the container platform (AWS's ECS or App Runner, Azure Container Apps, or Kubernetes) still has two questions it asks every few seconds, and the pilot answered neither: *is the process alive?* and *can it serve a request right now?* And when the firm deploys a new version, the platform stops the old containers: the pilot dropped whatever it was doing, so a client's enquiry, half saved, was lost. This step gives the platform its two answers and makes a stop finish the work in flight.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**Two probes, two questions.** A **probe** is a request the platform makes to the container on a schedule ([Azure Container Apps' health probes](https://learn.microsoft.com/en-us/azure/container-apps/health-probes) and [Kubernetes' probes](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/) work the same way).

| Probe | The question | When it fails, the platform | So it checks |
|---|---|---|---|
| Liveness, `/healthz` | Is the process alive? | restarts the container | nothing outside the process: it answers 200 as long as the process can answer at all |
| Readiness, `/readyz` | Can it serve a request now? | stops sending it traffic, and keeps it running | what a request needs: the database, the model host |

The difference matters. If liveness checked the database, a short database outage would make the platform restart every container at once, which helps nobody and drops all the work in flight. Readiness takes a container out of rotation until its database answers again, then puts it back. [Course 1's step 5.5](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/58/README.md) wrote a first health check; this step splits it into the two probes a platform calls.

**Readiness that tells the truth, quickly.** Readiness runs every check at the same time, each with a time limit, because a check that hangs would make the probe itself time out and say nothing about what is wrong. Each check reports `ok`, `failed` (it said no, or raised) or `timed out`, and the reply names them, so the person on call reads which dependency is down. 200 means ready; 503 (Service Unavailable, the HTTP code for "I cannot serve this now") means not.

**A clean stop.** To stop a container, the platform sends it SIGTERM, the signal that asks a process to stop, waits for a grace period (often 30 seconds), then kills it. uvicorn already waits for open connections when it gets SIGTERM, up to its `--timeout-graceful-shutdown` ([uvicorn's settings](https://uvicorn.dev/settings/)). The service's own part is to **drain**:

1. mark itself as draining, so readiness answers 503 and the load balancer stops sending new requests;
2. refuse new work with 503 straight away, rather than starting something it cannot finish;
3. wait for the requests in flight to end, up to a deadline shorter than the grace period, and report how many it had to drop.

Liveness stays 200 while draining: a platform that restarted a draining container would drop exactly the work the drain is finishing.

**Tested in memory.** The tests call the app through httpx's [ASGI transport](https://www.python-httpx.org/advanced/transports/#asgi-transport), as [course 1's step 5.4](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/56/README.md) teaches: no server, no port, no network. A test holds a request open with an `asyncio.Event`, starts a drain, and checks that the drain waits.

## Check questions

```question
id: liveness-database
prompt: Why must the liveness probe not check the database?
options:
  - Because the database is slow
  - Because a database outage would make the platform restart every container, dropping their work, when waiting is what helps
  - Because liveness probes cannot make network calls
answer: Because a database outage would make the platform restart every container, dropping their work, when waiting is what helps
explanation: >-
  A failed liveness probe means "restart me". A restart cannot fix the database. Readiness takes the container out of
  rotation instead, and puts it back when the database answers.
```

```question
id: why-time-limit
prompt: The model host hangs. What does readiness with a time limit per check give you that readiness without one does not?
options:
  - Nothing; the probe times out either way
  - An answer within the limit that names the model host as timed out, while the other checks still report
  - A restart of the model host
answer: An answer within the limit that names the model host as timed out, while the other checks still report
explanation: >-
  Without a limit the probe itself times out, and the platform learns only that the container did not answer. With
  one, the reply says which dependency is the problem.
```

```question
id: drain-order
prompt: In which order does a clean stop happen?
options:
  - Stop at once, then tell the load balancer
  - Answer 503 on readiness and refuse new work, then wait for the requests in flight up to a deadline, then exit
  - Wait for the requests in flight, then start refusing new work
answer: Answer 503 on readiness and refuse new work, then wait for the requests in flight up to a deadline, then exit
explanation: >-
  New work has to stop arriving before waiting for the old work makes sense. The deadline is shorter than the
  platform's grace period, so the service ends on its own terms and says what it dropped.
```

```question
id: liveness-while-draining
prompt: In your own words, why does /healthz stay 200 while the service drains?
answer: >-
  Because the process is alive and busy finishing requests. If liveness failed, the platform would restart the
  container and drop the very requests the drain is waiting for.
explanation: >-
  Draining is a readiness state, not a sign of a broken process.
```

## Hands-on

`main.py` gives you `State` (whether the service is draining, how many requests are in flight, and an `idle` event set when none is) and `PROBES`, the two paths the platform calls. Write three functions, and read `test_main.py` first:

- `readiness(checks, timeout_s)` runs every check at once with a time limit and says how each went.
- `make_app(checks, state, timeout_s)` returns the FastAPI app with `/healthz`, `/readyz`, and a middleware that refuses new work while draining and counts every other request while it runs.
- `drain(state, deadline_s)` begins a clean stop and returns how many requests were still in flight at the deadline.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/14`): an invented model host that never answers makes the service not ready, and a drain with nothing in flight is clean at once.

## Recap and next

You can answer the platform's two questions honestly, run readiness checks together with a time limit, and stop without dropping work in flight. **Next:** step 1.4. The image runs and stops well; the IT team now asks what is inside it.
