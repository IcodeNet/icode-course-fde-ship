"""Step 1.3: health and readiness the container platform can ask for, and a stop that finishes the work in flight.

Everything here runs in memory: the tests call the app through httpx's ASGI transport, with no server, no network
and no cloud account. Run it with `python main.py`.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

# A readiness check: an async function that says whether one thing the service needs answers, such as its database.
Check = Callable[[], Awaitable[bool]]

# Requests to these paths are the platform asking about the service; they are never counted as work in flight.
PROBES = frozenset({"/healthz", "/readyz"})


@dataclass
class State:
    """What the service knows about itself: whether it is stopping, and how many requests it is still serving.

    `idle` is set whenever no request is in flight, so a stop can wait for it instead of checking in a loop.
    """

    draining: bool = False
    in_flight: int = 0
    idle: asyncio.Event = field(default_factory=asyncio.Event)

    def __post_init__(self) -> None:
        self.idle.set()


async def readiness(checks: Mapping[str, Check], timeout_s: float) -> dict[str, str]:
    """Run every check at the same time, each limited to `timeout_s` seconds, and say how each went, in the order of
    `checks`: "ok" when it returns True, "failed" when it returns False or raises, "timed out" when it takes longer.

    One check that hangs or raises never stops the others from being reported.
    """
    raise NotImplementedError("Not implemented: readiness")


def make_app(checks: Mapping[str, Check], state: State, timeout_s: float = 1.0) -> FastAPI:
    """The service's app, with its probes and its count of work in flight. Routes for real work are added to it.

    - GET /healthz: 200 {"status": "alive"}, always, even while draining: the process is alive, and a platform that
      restarts a draining container would drop the work it is finishing.
    - GET /readyz: while draining, 503 {"status": "draining"} without running the checks. Otherwise the readiness of
      `checks` with `timeout_s`: 200 {"status": "ready", "checks": {...}} when every check is "ok", else
      503 {"status": "not ready", "checks": {...}}.
    - Every other request: while draining, 503 {"status": "draining"} at once, never counted. Otherwise it is
      counted in `state.in_flight` while it runs, and `state.idle` is cleared while any request is in flight and set
      when the last one ends, whether it succeeds or raises.
    """
    raise NotImplementedError("Not implemented: make_app")


async def drain(state: State, deadline_s: float) -> int:
    """Begin a clean stop: mark the service as draining, then wait until no request is in flight or `deadline_s`
    seconds pass, whichever comes first. Return how many requests were still in flight at the end: 0 is a clean stop.

    Call it when the stop begins, as the platform sends SIGTERM (the signal that asks a process to stop). Pick a
    deadline shorter than the platform's grace period, after which it kills the container outright.
    """
    raise NotImplementedError("Not implemented: drain")


if __name__ == "__main__":
    import httpx

    async def database() -> bool:
        return True

    async def model_host() -> bool:
        await asyncio.sleep(5)  # an invented model host that never answers in time
        return True

    async def show() -> None:
        state = State()
        app = make_app({"database": database, "model_host": model_host}, state, timeout_s=0.2)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://intake") as client:
            for path in ("/healthz", "/readyz"):
                reply = await client.get(path)
                print(path, reply.status_code, reply.json())
            print("stopping: requests still in flight =", await drain(state, 1.0))
            reply = await client.get("/readyz")
            print("/readyz", reply.status_code, reply.json())

    asyncio.run(show())
