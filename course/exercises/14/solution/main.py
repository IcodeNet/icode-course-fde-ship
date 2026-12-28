"""Step 1.3: health and readiness the container platform can ask for, and a stop that finishes the work in flight.

Everything here runs in memory: the tests call the app through httpx's ASGI transport, with no server, no network
and no cloud account. Run it with `python main.py`.
"""

import asyncio
import contextlib
import secrets
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

# A readiness check: an async function that says whether one thing the service needs answers, such as its database.
Check = Callable[[], Awaitable[bool]]

# Requests to these paths are the platform asking about the service, or telling it to drain; they are never counted
# as work in flight.
UNCOUNTED = frozenset({"/healthz", "/readyz", "/drain"})

# The addresses of this computer itself (IPv4's and IPv6's loopback). Only a caller inside the container, such as a
# Kubernetes preStop hook, may start a drain. The service listens on 0.0.0.0 (step 1.1), so the hook's request comes
# from 127.0.0.1. The check trusts the client address uvicorn gives the app: never run the service with
# --forwarded-allow-ips='*' (or FORWARDED_ALLOW_IPS=*), which lets any caller name itself 127.0.0.1 in a header, or
# behind a proxy in the same pod that hides the real caller. Where that cannot be promised, give make_app a drain
# token too.
LOOPBACK = frozenset({"127.0.0.1", "::1"})


@dataclass
class State:
    """What the service knows about itself: whether it is stopping, and how many requests it is still serving.

    `idle` is set whenever no request is in flight, so a stop can wait for it instead of checking in a loop. A State
    made with requests already in flight, such as State(in_flight=2), starts with `idle` clear.
    """

    draining: bool = False
    in_flight: int = 0
    idle: asyncio.Event = field(default_factory=asyncio.Event)

    def __post_init__(self) -> None:
        if self.in_flight == 0:
            self.idle.set()


async def readiness(checks: Mapping[str, Check], timeout_s: float) -> dict[str, str]:
    """Run every check at the same time, each limited to `timeout_s` seconds, and say how each went, in the order of
    `checks`: "ok" when it returns True, "failed" when it returns something else or raises (a TimeoutError of its own
    included), "timed out" when the limit ran out.

    One check that hangs or raises never stops the others from being reported. A check that is cut off at its limit
    is cancelled; if it then takes time to clean up, the answer waits for that too.
    """

    async def one(check: Check) -> str:
        try:
            async with asyncio.timeout(timeout_s) as limit:
                return "ok" if await check() is True else "failed"
        except TimeoutError:
            return "timed out" if limit.expired() else "failed"
        except Exception:
            return "failed"

    running = {name: asyncio.ensure_future(one(check)) for name, check in checks.items()}
    return {name: await task for name, task in running.items()}


async def drain(state: State, deadline_s: float, settle_s: float = 5.0) -> int:
    """Begin a clean stop: mark the service as draining, so readiness answers 503, and keep serving.

    First wait `settle_s` seconds whatever happens (or `deadline_s`, if that is shorter): requests go on arriving for
    a few seconds after a stop begins, until every load balancer has heard, and the service must still be listening
    for them. Then wait until no request is in flight, up to `deadline_s` seconds from the start. Return how many
    requests were still in flight at the end: 0 is a clean stop.

    The deadline is one fixed time, and `state.in_flight` is looked at again every time `state.idle` wakes the
    drain: the last request can end and a new one start in the same moment, and the drain must not stop for that.

    Start it before uvicorn's own shutdown, which stops listening first: from a Kubernetes preStop hook that calls
    POST /drain, as make_app provides.
    """
    state.draining = True
    loop = asyncio.get_running_loop()
    end = loop.time() + deadline_s
    await asyncio.sleep(min(settle_s, deadline_s))
    while state.in_flight and (left := end - loop.time()) > 0:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(state.idle.wait(), left)
    return state.in_flight


def make_app(
    checks: Mapping[str, Check],
    state: State,
    timeout_s: float = 1.0,
    drain_s: float = 20.0,
    settle_s: float = 5.0,
    drain_token: str | None = None,
) -> FastAPI:
    """The service's app, with its probes, its drain and its count of work in flight. Routes for real work are added
    to it.

    - GET /healthz: 200 {"status": "alive"}, always, even while draining: the process is alive, and a platform that
      restarts a draining container would drop the work it is finishing.
    - GET /readyz: while draining, 503 {"status": "draining"} without running the checks. Otherwise the readiness of
      `checks` with `timeout_s`; if a drain began while they ran, 503 {"status": "draining"} after all. Else
      200 {"status": "ready", "checks": {...}} when every check is "ok", or 503 {"status": "not ready", "checks": ...}.
    - POST /drain: only from a LOOPBACK address and, when `drain_token` is given, only with exactly that token in
      the X-Drain-Token header, compared in constant time, so the time taken says nothing about how much of the
      token was right (anyone else gets 403 {"status": "forbidden"}):
      drain(state, drain_s, settle_s), then 200 {"status": "drained", "in_flight": <what drain returned>}. It answers
      once the drain is over, so a preStop hook that calls it waits for the drain.
    - Every other request, draining or not, is served and counted in `state.in_flight` while it runs: `state.idle`
      is cleared while any request is in flight and set when the last one ends, whether it succeeds or raises.

    An empty `drain_token` ("", as an unset environment variable is often read) raises ValueError at once: it would
    let an empty X-Drain-Token header drain the service. Pass None for no token.
    """
    if drain_token == "":
        raise ValueError("drain_token is empty: give the token, or None for no token")
    app = FastAPI()

    @app.middleware("http")
    async def count(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.url.path in UNCOUNTED:
            return await call_next(request)
        state.in_flight += 1
        state.idle.clear()
        try:
            return await call_next(request)
        finally:
            state.in_flight -= 1
            if state.in_flight == 0:
                state.idle.set()

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "alive"}

    @app.get("/readyz")
    async def readyz() -> JSONResponse:
        if state.draining:
            return JSONResponse({"status": "draining"}, status_code=503)
        results = await readiness(checks, timeout_s)
        if state.draining:
            return JSONResponse({"status": "draining"}, status_code=503)
        ready = all(result == "ok" for result in results.values())
        body = {"status": "ready" if ready else "not ready", "checks": results}
        return JSONResponse(body, status_code=200 if ready else 503)

    @app.post("/drain")
    async def start_drain(request: Request) -> JSONResponse:
        if request.client is None or request.client.host not in LOOPBACK:
            return JSONResponse({"status": "forbidden"}, status_code=403)
        given = request.headers.get("X-Drain-Token")
        if drain_token is not None and (
            given is None or not secrets.compare_digest(given.encode(), drain_token.encode())
        ):
            return JSONResponse({"status": "forbidden"}, status_code=403)
        left = await drain(state, drain_s, settle_s)
        return JSONResponse({"status": "drained", "in_flight": left})

    return app


if __name__ == "__main__":
    import httpx

    async def database() -> bool:
        return True

    async def model_host() -> bool:
        await asyncio.sleep(5)  # an invented model host that never answers in time
        return True

    async def show() -> None:
        state = State()
        app = make_app({"database": database, "model_host": model_host}, state, timeout_s=0.2, settle_s=1.0)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://intake") as client:
            for path in ("/healthz", "/readyz"):
                reply = await client.get(path)
                print(path, reply.status_code, reply.json())
            reply = await client.post("/drain")  # as a preStop hook would, from inside the container, after settle_s
            print("/drain", reply.status_code, reply.json())
            reply = await client.get("/readyz")
            print("/readyz", reply.status_code, reply.json())

    asyncio.run(show())
