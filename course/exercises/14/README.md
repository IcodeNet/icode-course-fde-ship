# Health, readiness and a clean stop

## Concept

Step 1.2 made the service refuse to start with bad settings. Once it has started, the container platform (Kubernetes, Azure Container Apps, or AWS's ECS, its Elastic Container Service) still has two questions it asks every few seconds, and the pilot answered neither: *is the process alive?* and *can it serve a request right now?* And when the firm deploys a new version, the platform stops the old containers: the pilot dropped whatever it was doing, so a client's enquiry, half saved, was lost. This step gives the platform its two answers and makes a stop finish the work in flight.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**Two probes, two questions.** A **probe** is a request the platform makes to the container on a schedule ([Azure Container Apps' health probes](https://learn.microsoft.com/en-us/azure/container-apps/health-probes) and [Kubernetes' probes](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/) work the same way). Kubernetes and Azure Container Apps ask both questions with probes of these two kinds. ECS splits them: a container health check, a command it runs inside the container, plays the liveness role, and the load balancer's health check of its target group, an HTTP request to a path you choose, plays the readiness role.

| Probe | The question | When it fails, the platform | So it checks |
|---|---|---|---|
| Liveness, `/healthz` | Is the process alive? | restarts the container | nothing outside the process: it answers 200 as long as the process can answer at all |
| Readiness, `/readyz` | Can it serve a request now? | stops sending it traffic, and keeps it running | what a request needs: the database, the model host |

The difference matters. If liveness checked the database, a short database outage would make the platform restart every container at once, which helps nobody and drops all the work in flight. Readiness takes a container out of rotation until its database answers again, then puts it back. [Course 1's step 5.5](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/58/README.md) wrote a first health check; this step splits it into the two probes a platform calls.

**Readiness that tells the truth, quickly.** Readiness runs every check at the same time, each with a time limit, because a check that hangs would make the probe itself time out and say nothing about what is wrong. Each check reports `ok`, `failed` (it said no, or raised) or `timed out`, and the reply names them, so the person on call reads which dependency is down. 200 means ready; 503 (Service Unavailable, the HTTP code for "I cannot serve this now") means not.

**A clean stop, in the right order.** To stop a container, the platform takes it out of its load balancer and sends it SIGTERM, the signal that asks a process to stop; after a grace period (often 30 seconds) it kills it. Two facts set the order of what the service does:

- **Requests keep arriving for a few seconds.** Taking a container out of the load balancer is a change that takes a few seconds to reach every node and proxy, so requests go on arriving after the stop has begun. Refusing them would turn a clean deployment into errors for clients, so the service keeps serving them.
- **uvicorn's own shutdown comes last.** On SIGTERM, uvicorn stops listening, waits for the requests in flight up to `--timeout-graceful-shutdown`, and only then runs the app's shutdown code ([uvicorn's settings](https://uvicorn.dev/settings/)). A drain started from the app's shutdown code would begin after the work is already over, with no way left to answer a probe.

So the drain starts **before** uvicorn's shutdown, and the service keeps serving through it:

1. **Stopping begins.** On Kubernetes, a `preStop` hook (a command the platform runs inside the container before it sends SIGTERM) calls `POST /drain` from inside the container; the route answers only to this computer's own addresses. The service marks itself as draining, so readiness answers 503.
2. **Keep serving while the change spreads.** New requests are still served and counted; the drain waits until none is in flight, up to a deadline, and the hook waits for the drain.
3. **SIGTERM.** uvicorn stops listening and finishes what is left. Where there is no `preStop` hook (ECS, for one, has none), uvicorn 0.58.0, the version course 1 pins, has `--timeout-lame-duck`: after SIGTERM it keeps accepting connections for that many seconds, closing each after its next response, before it stops listening.
4. **The grace period covers it all.** Set it above the drain's deadline (or the lame-duck time), plus `--timeout-graceful-shutdown`, plus a few seconds, so the platform never kills a container that is still finishing.

Liveness stays 200 while draining: a platform that restarted a draining container would drop exactly the work the drain is finishing.

**Tested in memory.** ASGI (the Asynchronous Server Gateway Interface) is the interface between a Python web server, such as uvicorn, and an app, such as FastAPI's. The tests call the app through httpx's [ASGI transport](https://www.python-httpx.org/advanced/transports/#asgi-transport), as [course 1's step 5.4](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/56/README.md) teaches: no server, no port, no network. A test holds a request open with an `asyncio.Event`, starts a drain, and checks that the drain waits. One limit to know: a middleware written with `@app.middleware("http")` stops counting a streamed reply when its headers are sent, not when its body ends; a service that streams model replies counts in a pure ASGI middleware instead.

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
  - Run the drain from the app's shutdown code once SIGTERM arrives, and refuse every new request with 503
  - Start draining before SIGTERM (a preStop hook calls POST /drain), answer 503 on readiness but keep serving, wait for the work in flight, then let uvicorn stop listening and finish
  - Stop listening at once, then tell the load balancer
answer: Start draining before SIGTERM (a preStop hook calls POST /drain), answer 503 on readiness but keep serving, wait for the work in flight, then let uvicorn stop listening and finish
explanation: >-
  uvicorn runs the app's shutdown code only after it has stopped listening and waited for the requests in flight,
  so a drain started there comes too late. Requests keep arriving for a few seconds after a stop begins, so they
  are served, not refused. The grace period covers the drain and uvicorn's own wait.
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

`main.py` gives you `State` (whether the service is draining, how many requests are in flight, and an `idle` event set when none is), `UNCOUNTED`, the paths that are never counted as work, and `LOOPBACK`, this computer's own addresses. Write three functions, and read `test_main.py` first:

- `readiness(checks, timeout_s)` runs every check at once with a time limit and says how each went.
- `drain(state, deadline_s)` begins a clean stop: readiness answers 503, the service keeps serving, and it returns how many requests were still in flight at the deadline.
- `make_app(checks, state, timeout_s, drain_s)` returns the FastAPI app with `/healthz`, `/readyz` (which looks at draining again after its checks), `POST /drain` for this computer only, and a middleware that counts every other request while it runs, draining or not.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/14`): an invented model host that never answers makes the service not ready, and `POST /drain`, as a preStop hook sends it, is clean at once with nothing in flight.

## Recap and next

You can answer the platform's two questions honestly, run readiness checks together with a time limit, and stop without dropping work in flight. **Next:** step 1.4. The image runs and stops well; the IT team now asks what is inside it.
