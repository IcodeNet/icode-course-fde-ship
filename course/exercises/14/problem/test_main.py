"""Tests for step 1.3. The app runs in memory behind httpx's ASGI transport: no server, no network, no cloud."""

import asyncio
import time

import httpx

from main import State, drain, make_app, readiness


async def ok():
    return True


async def no():
    return False


async def broken():
    raise ConnectionError("db.acme-law.example refused the connection")


async def slow():
    await asyncio.sleep(5)
    return True


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 10))


def client_for(app):
    # An error in the app comes back as a 500 reply, as a real server sends it, so a test sees a status, not a crash.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://intake.acme-law.example")


async def until(condition):
    for _ in range(500):
        if condition():
            return
        await asyncio.sleep(0.001)
    raise AssertionError("the condition never became true")


def with_work(state, checks=None):
    """The app with a route that holds each request until the test lets it go."""
    app = make_app(checks or {}, state)
    gate = asyncio.Event()

    @app.post("/enquiries")
    async def take() -> dict[str, str]:
        await gate.wait()
        return {"status": "taken"}

    @app.post("/fails")
    async def fails() -> dict[str, str]:
        raise RuntimeError("the enquiry store is down")

    return app, gate


# readiness: every check, at once, each with a time limit.


def test_each_check_says_how_it_went_in_order():
    checks = {"database": ok, "model_host": no, "secrets": broken}
    assert run(readiness(checks, 0.5)) == {"database": "ok", "model_host": "failed", "secrets": "failed"}


def test_a_slow_check_times_out_without_holding_the_others_up():
    checks = {"model_host": slow, "database": ok, "cache": slow, "queue": slow, "store": slow}
    started = time.monotonic()
    assert run(readiness(checks, 0.3)) == {
        "model_host": "timed out",
        "database": "ok",
        "cache": "timed out",
        "queue": "timed out",
        "store": "timed out",
    }
    # At the same time: about 0.3 seconds in all. One after another would take 1.2, and no limit the full 5.
    assert time.monotonic() - started < 0.9


def test_no_checks_is_an_empty_answer():
    assert run(readiness({}, 0.1)) == {}


def test_a_check_that_returns_something_falsy_has_failed():
    async def nothing():
        return None

    assert run(readiness({"database": nothing}, 0.1)) == {"database": "failed"}


# make_app: the probes.


def test_health_is_alive_and_counts_nothing():
    async def scenario():
        state = State()
        async with client_for(make_app({"database": no}, state)) as client:
            reply = await client.get("/healthz")
            assert (reply.status_code, reply.json()) == (200, {"status": "alive"})
            assert state.in_flight == 0 and state.idle.is_set()

    run(scenario())


def test_ready_when_every_check_answers():
    async def scenario():
        async with client_for(make_app({"database": ok, "model_host": ok}, State())) as client:
            reply = await client.get("/readyz")
            assert reply.status_code == 200
            assert reply.json() == {"status": "ready", "checks": {"database": "ok", "model_host": "ok"}}

    run(scenario())


def test_not_ready_names_what_failed_and_uses_the_time_limit():
    async def scenario():
        app = make_app({"database": broken, "model_host": slow, "secrets": ok}, State(), timeout_s=0.05)
        async with client_for(app) as client:
            reply = await client.get("/readyz")
            assert reply.status_code == 503
            assert reply.json() == {
                "status": "not ready",
                "checks": {"database": "failed", "model_host": "timed out", "secrets": "ok"},
            }

    run(scenario())


def test_the_default_time_limit_is_one_second():
    async def late():
        await asyncio.sleep(0.3)
        return True

    async def later():
        await asyncio.sleep(1.2)
        return True

    async def scenario():
        async with client_for(make_app({"model_host": late}, State())) as client:
            assert (await client.get("/readyz")).status_code == 200
        async with client_for(make_app({"model_host": later}, State())) as client:
            assert (await client.get("/readyz")).json()["checks"] == {"model_host": "timed out"}

    run(scenario())


def test_while_draining_ready_is_503_without_running_the_checks_and_health_stays_alive():
    calls = []

    async def counted():
        calls.append(1)
        return True

    async def scenario():
        state = State(draining=True)
        async with client_for(make_app({"database": counted}, state)) as client:
            reply = await client.get("/readyz")
            assert (reply.status_code, reply.json()) == (503, {"status": "draining"})
            assert (await client.get("/healthz")).status_code == 200
        assert calls == []

    run(scenario())


# make_app: work in flight.


def test_a_request_is_counted_while_it_runs():
    async def scenario():
        state = State()
        app, gate = with_work(state)
        async with client_for(app) as client:
            pending = asyncio.create_task(client.post("/enquiries"))
            await until(lambda: state.in_flight == 1)
            assert not state.idle.is_set()
            second = asyncio.create_task(client.post("/enquiries"))
            await until(lambda: state.in_flight == 2)
            await client.get("/readyz")
            assert state.in_flight == 2
            gate.set()
            assert (await pending).json() == {"status": "taken"} and (await second).status_code == 200
        assert state.in_flight == 0 and state.idle.is_set()

    run(scenario())


def test_a_request_that_raises_is_still_uncounted():
    async def scenario():
        state = State()
        app, _ = with_work(state)
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://intake.acme-law.example") as client:
            assert (await client.post("/fails")).status_code == 500
        assert state.in_flight == 0 and state.idle.is_set()

    run(scenario())


def test_new_work_is_refused_while_draining_and_never_counted():
    async def scenario():
        state = State(draining=True)
        app, gate = with_work(state)
        gate.set()
        async with client_for(app) as client:
            reply = await client.post("/enquiries")
            assert (reply.status_code, reply.json()) == (503, {"status": "draining"})
        assert state.in_flight == 0

    run(scenario())


# drain: a clean stop.


def test_a_stop_with_nothing_in_flight_is_clean_at_once():
    async def scenario():
        state = State()
        started = time.monotonic()
        assert await drain(state, 5) == 0
        assert state.draining and time.monotonic() - started < 1

    run(scenario())


def test_a_stop_waits_for_the_work_in_flight_to_finish():
    async def scenario():
        state = State()
        app, gate = with_work(state)
        async with client_for(app) as client:
            pending = asyncio.create_task(client.post("/enquiries"))
            await until(lambda: state.in_flight == 1)
            stopping = asyncio.create_task(drain(state, 5))
            await asyncio.sleep(0.05)
            assert not stopping.done()
            assert (await client.get("/readyz")).status_code == 503
            assert (await client.post("/enquiries")).status_code == 503
            gate.set()
            assert (await pending).status_code == 200
            assert await stopping == 0

    run(scenario())


def test_a_stop_gives_up_at_its_deadline_and_says_what_it_dropped():
    async def scenario():
        state = State()
        app, gate = with_work(state)
        async with client_for(app) as client:
            pending = [asyncio.create_task(client.post("/enquiries")) for _ in range(2)]
            await until(lambda: state.in_flight == 2)
            started = time.monotonic()
            assert await drain(state, 0.05) == 2
            assert time.monotonic() - started < 1
            gate.set()
            await asyncio.gather(*pending)

    run(scenario())
