"""Tests for step 3.2. Secrets Manager is played in memory by moto and the model provider by a small class: no AWS
account, no provider and no network."""

from datetime import UTC, datetime, timedelta

import pytest
from moto import mock_aws

from main import (
    NAME,
    Instance,
    Provider,
    RotationError,
    finish_rotation,
    revoke_refusal,
    stages,
    start_rotation,
    store,
)

TTL = timedelta(minutes=5)
START = datetime(2027, 1, 18, 9, 0, tzinfo=UTC)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("MOTO_ACCOUNT_ID", "000000000000")
    with mock_aws():
        yield store()


def value(client, stage):
    return client.get_secret_value(SecretId=NAME, VersionStage=stage)["SecretString"]


# start_rotation: one pending version, however often the step runs.


def test_the_new_key_is_stored_as_pending_and_the_current_one_stays(client):
    first = client.create_secret(Name=NAME, SecretString="sk-test-old")["VersionId"]
    pending = start_rotation(client, NAME, lambda: "sk-test-new")
    assert stages(client, NAME) == {first: ["AWSCURRENT"], pending: ["AWSPENDING"]}
    assert value(client, "AWSCURRENT") == "sk-test-old" and value(client, "AWSPENDING") == "sk-test-new"


def test_running_the_first_step_again_keeps_the_rotation_in_progress(client):
    client.create_secret(Name=NAME, SecretString="sk-test-old")
    pending = start_rotation(client, NAME, lambda: "sk-test-new")
    assert start_rotation(client, NAME, lambda: "sk-test-other") == pending
    assert value(client, "AWSPENDING") == "sk-test-new" and len(stages(client, NAME)) == 2


def test_a_retry_makes_no_second_key_at_the_provider(client):
    provider = Provider()
    client.create_secret(Name=NAME, SecretString=provider.create_key())
    start_rotation(client, NAME, provider.create_key)
    start_rotation(client, NAME, provider.create_key)
    assert len(provider.valid) == 2


def test_after_a_finished_rotation_a_new_one_can_start(client):
    client.create_secret(Name=NAME, SecretString="sk-test-one")
    start_rotation(client, NAME, lambda: "sk-test-two")
    finish_rotation(client, NAME)
    third = start_rotation(client, NAME, lambda: "sk-test-three")
    assert value(client, "AWSPENDING") == "sk-test-three" and stages(client, NAME)[third] == ["AWSPENDING"]


# finish_rotation: AWSCURRENT moves; AWSPREVIOUS is the old one.


def test_finishing_moves_current_to_the_new_key(client):
    first = client.create_secret(Name=NAME, SecretString="sk-test-old")["VersionId"]
    pending = start_rotation(client, NAME, lambda: "sk-test-new")
    assert finish_rotation(client, NAME) == pending
    assert value(client, "AWSCURRENT") == "sk-test-new" and value(client, "AWSPREVIOUS") == "sk-test-old"
    labels = stages(client, NAME)
    assert "AWSPREVIOUS" in labels[first] and "AWSCURRENT" in labels[pending] and "AWSPENDING" in labels[pending]


def test_finishing_with_no_rotation_in_progress_is_refused(client):
    client.create_secret(Name=NAME, SecretString="sk-test-old")
    with pytest.raises(RotationError, match=f"^{NAME} has no rotation in progress.$"):
        finish_rotation(client, NAME)
    start_rotation(client, NAME, lambda: "sk-test-new")
    finish_rotation(client, NAME)
    with pytest.raises(RotationError):
        finish_rotation(client, NAME)


# revoke_refusal: the old key goes only when nothing can still use it.


def test_the_old_key_waits_one_ttl_after_the_switch():
    switched = START
    assert revoke_refusal(switched, START + TTL - timedelta(seconds=1), TTL, None) == (
        "Not yet: a copy of the service may hold the old key until 2027-01-18T09:05:00+00:00."
    )
    assert revoke_refusal(switched, START, TTL, START) is not None
    assert revoke_refusal(switched, START + TTL, TTL, None) is None


def test_a_use_after_every_cache_moved_means_something_else_holds_it():
    late = START + TTL + timedelta(minutes=3)
    assert revoke_refusal(START, START + timedelta(hours=1), TTL, late) == (
        "The old key was used at 2027-01-18T09:08:00+00:00, after every cache should have moved; "
        "find what still uses it before revoking."
    )
    assert revoke_refusal(START, START + timedelta(hours=1), TTL, START + TTL) is not None


def test_a_use_before_the_caches_moved_is_expected():
    assert revoke_refusal(START, START + timedelta(hours=1), TTL, START + TTL - timedelta(seconds=1)) is None


# A whole rotation, played minute by minute: no request fails.


def play(client, revoke_at):
    """Three copies of the service, read at different moments, call the provider every 30 seconds for 20 minutes.
    The rotation starts at 09:01 and finishes at 09:02; the old key is revoked at `revoke_at`, or when
    revoke_refusal allows it if `revoke_at` is None. Returns the failed requests and when the old key went."""
    provider = Provider()
    old = provider.create_key()
    client.create_secret(Name=NAME, SecretString=old)
    copies = [Instance(client, TTL) for _ in range(3)]
    switched, revoked, failures = START + timedelta(minutes=2), None, 0
    for step in range(40):
        now = START + timedelta(seconds=30 * step)
        if now == START + timedelta(minutes=1):
            start_rotation(client, NAME, provider.create_key)
        if now == switched:
            finish_rotation(client, NAME)
        allowed = now >= switched and revoke_refusal(switched, now, TTL, provider.last_used.get(old)) is None
        if revoked is None and (now == revoke_at if revoke_at else allowed):
            provider.revoke(old)
            revoked = now
        for number, copy in enumerate(copies):
            if step >= number:
                failures += not provider.call(copy.current_key(now), now)
    return failures, revoked


def test_a_rotation_in_this_order_fails_no_request(client):
    failures, revoked = play(client, None)
    assert failures == 0 and revoked == START + timedelta(minutes=7)


def test_revoking_at_the_switch_fails_requests(client):
    failures, _ = play(client, START + timedelta(minutes=2))
    assert failures > 0
