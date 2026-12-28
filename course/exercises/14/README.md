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
- **uvicorn's own shutdown comes last.** On SIGTERM, uvicorn stops listening, waits for the requests in flight up to `--timeout-graceful-shutdown` (with no limit at all unless you set it), and only then runs the app's shutdown code ([uvicorn's settings](https://uvicorn.dev/settings/)). A drain started from the app's shutdown code would begin after the work is already over, with no way left to answer a probe.

So, on Kubernetes, the drain starts **before** uvicorn's shutdown, and the service keeps serving through it:

1. **Stopping begins.** A `preStop` hook is a command the platform runs inside the container before it sends SIGTERM. It must be an `exec` hook: an `httpGet` hook is sent by the kubelet (the agent that runs the pods on each node) from the node's address, which `/drain` refuses. `python:3.12-slim` has no `curl`, so the hook uses Python, on the service's port from step 1.1:

   ```yaml
   lifecycle:
     preStop:
       exec:
         command: ["python", "-c", "import urllib.request as u; u.urlopen(u.Request('http://127.0.0.1:8000/drain', method='POST'), timeout=60)"]
   ```

   The route answers only to this computer's own addresses. The service marks itself as draining, so readiness answers 503. The hook's `timeout=60` must stay above the drain's deadline (20 seconds by default): if the hook gave up first, the platform would send SIGTERM while requests are still in flight. When the service has a drain token (see "Who may start a drain" below), the hook sends it too, read from the same environment variable, `INTAKE_DRAIN_TOKEN`:

   ```yaml
   lifecycle:
     preStop:
       exec:
         command: ["python", "-c", "import os, urllib.request as u; u.urlopen(u.Request('http://127.0.0.1:8000/drain', method='POST', headers={'X-Drain-Token': os.environ['INTAKE_DRAIN_TOKEN']}), timeout=60)"]
   ```
2. **Keep serving while the change spreads.** The drain always waits a settle time first (5 seconds by default), serving every request, because the change takes that long to reach every node, every kube-proxy (the component that routes a Service's traffic on each node) and every load balancer, even when nothing is in flight. Then it waits until no request is in flight, up to its deadline, and the hook waits for the drain.
3. **SIGTERM.** uvicorn stops listening and finishes what is left, up to `--timeout-graceful-shutdown`. That setting has no default limit: unless you set it, uvicorn waits for ever, and the platform kills it mid-work at the end of the grace period. Start uvicorn with `--timeout-graceful-shutdown 5`, say.
4. **The grace period covers it all.** Set Kubernetes' `terminationGracePeriodSeconds` above the drain's deadline (which includes its settle time), plus `--timeout-graceful-shutdown`, plus a few seconds, so the platform never kills a container that is still finishing. With this step's defaults: the drain takes at most 20 seconds (its 5-second settle time is inside those 20, not added to them), uvicorn's graceful wait at most 5 more, so 25 seconds, plus a margin of 10 seconds for the hook's own Python to start and for the signal to arrive: `terminationGracePeriodSeconds: 35`. Kubernetes' default of 30 seconds would leave only 5 seconds of margin.

Other platforms do this part differently:

- **ECS** has no preStop hook and needs none for this: it takes a task out of its load balancer's target groups before it sends SIGTERM, and the target group's **deregistration delay** (the time a load balancer lets open connections finish after a target is removed) lets the requests in flight end ([ECS task lifecycle](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-lifecycle-explanation.html)). The grace period (`stopTimeout`) then covers uvicorn's own wait.
- **Azure Container Apps** sends SIGTERM, then SIGKILL after its grace period (30 seconds by default), with no hook before it ([shutdown](https://learn.microsoft.com/azure/container-apps/application-lifecycle-management#shutdown)). There, uvicorn 0.58.0 (the version course 1 pins) has `--timeout-lame-duck`: after SIGTERM it keeps accepting connections for that many seconds, closing each after its next response, before it stops listening. Lame duck is a separate mechanism, not a drain: nothing calls `/drain`, so readiness stays 200 meanwhile. The grace period covers the lame-duck time plus `--timeout-graceful-shutdown`.

**Who may start a drain.** A drain cannot be undone, so `/drain` answers only to this computer's own addresses (127.0.0.1 and ::1; the service listens on 0.0.0.0, so the hook's request comes from 127.0.0.1). That check trusts the client address uvicorn hands the app. Never run the service with `--forwarded-allow-ips='*'` (or `FORWARDED_ALLOW_IPS=*`), which lets uvicorn believe any caller that writes `X-Forwarded-For: 127.0.0.1` in a header, and never behind a proxy in the same pod that hides the real caller. Where that cannot be promised, give `make_app` a `drain_token`, set from the environment variable `INTAKE_DRAIN_TOKEN`, which the hook also reads and sends in an `X-Drain-Token` header (the second hook above). An empty token is refused when the app is made, because an empty header would then match it. Another way is to have the hook simply sleep for the settle time instead of calling the route, but `make_app` still adds `POST /drain`, so then too give it a `drain_token`, or block `/drain` at the proxy, so nothing outside can reach it.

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
  - An answer soon after the limit, which names the model host as timed out, while the other checks still report
  - A restart of the model host
answer: An answer soon after the limit, which names the model host as timed out, while the other checks still report
explanation: >-
  Without a limit the probe itself times out, and the platform learns only that the container did not answer. With
  one, the reply says which dependency is the problem.
```

```question
id: drain-order
prompt: In which order does a clean stop happen?
options:
  - Run the drain from the app's shutdown code once SIGTERM arrives, and refuse every new request with 503
  - Start draining before SIGTERM (a preStop hook calls POST /drain), answer 503 on readiness but keep serving for a settle time and while work is in flight, then let uvicorn stop listening and finish
  - Stop listening at once, then tell the load balancer
answer: Start draining before SIGTERM (a preStop hook calls POST /drain), answer 503 on readiness but keep serving for a settle time and while work is in flight, then let uvicorn stop listening and finish
explanation: >-
  uvicorn runs the app's shutdown code only after it has stopped listening and waited for the requests in flight,
  so a drain started there comes too late. Requests keep arriving for a few seconds after a stop begins, so they
  are served, not refused, for a settle time even when nothing is in flight. The grace period covers the drain and
  uvicorn's own wait.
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
- `drain(state, deadline_s, settle_s)` begins a clean stop: readiness answers 503, the service keeps serving for the settle time and then until nothing is in flight, up to one fixed deadline, and it returns how many requests were still in flight at the end.
- `make_app(checks, state, timeout_s, drain_s, settle_s, drain_token)` returns the FastAPI app with `/healthz`, `/readyz` (which looks at draining again after its checks), `POST /drain` for this computer only (and with exactly the token, when one is given; an empty token raises `ValueError`), and a middleware that counts every other request while it runs, draining or not.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/14`): an invented model host that never answers makes the service not ready, and `POST /drain`, as a preStop hook sends it, keeps serving for its settle time (1 second here) before it reports a clean stop.

## Recap and next

You can answer the platform's two questions honestly, run readiness checks together with a time limit, and stop without dropping work in flight. **Next:** step 1.4. The image runs and stops well; the IT team now asks what is inside it.
