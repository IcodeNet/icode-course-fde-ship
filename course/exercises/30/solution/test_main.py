"""Tests for step 3.1. Secrets Manager is played in memory by moto: no AWS account, no network and no key."""

import traceback
from datetime import UTC, datetime, timedelta

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError, NoCredentialsError
from moto import mock_aws

from main import NAMES, Secret, SecretMissing, StartupError, cached, child_environment, fetch, load_secrets, store

KEY, PASSWORD = NAMES
NOW = datetime(2027, 1, 18, 9, 0, tzinfo=UTC)
TTL = timedelta(minutes=5)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("MOTO_ACCOUNT_ID", "000000000000")
    with mock_aws():
        yield store()


def put(client, name, value):
    return client.create_secret(Name=name, SecretString=value)["VersionId"]


# fetch: by name, the current version, never an empty string.


def test_the_current_version_is_read_with_its_version_id(client):
    version = put(client, KEY, "sk-test-one")
    found = fetch(client, KEY, NOW)
    assert (found.name, found.version_id, found.value.get_secret_value(), found.fetched_at) == (
        KEY,
        version,
        "sk-test-one",
        NOW,
    )


def test_the_pending_version_of_a_rotation_is_not_read(client):
    first = put(client, KEY, "sk-test-one")
    client.put_secret_value(SecretId=KEY, SecretString="sk-test-two", VersionStages=["AWSPENDING"])
    found = fetch(client, KEY, NOW)
    assert found.version_id == first and found.value.get_secret_value() == "sk-test-one"


def test_a_value_never_shows_when_a_secret_is_printed(client):
    put(client, KEY, "sk-test-one")
    found = fetch(client, KEY, NOW)
    assert "sk-test-one" not in str(found) and "sk-test-one" not in repr(found)


def test_a_missing_secret_is_refused_by_name(client):
    with pytest.raises(SecretMissing) as refused:
        fetch(client, KEY, NOW)
    assert str(refused.value) == f"{KEY} is not in the secret store."
    assert refused.value.__cause__ is None and refused.value.__suppress_context__


class Answering:
    """A store that answers with a fixed reply, such as a secret whose text is empty."""

    def __init__(self, answer):
        self.answer = answer

    def get_secret_value(self, **asked):
        return self.answer


def test_an_empty_secret_is_refused_not_used():
    with pytest.raises(SecretMissing, match=f"^{KEY} has no value.$"):
        fetch(Answering({"Name": KEY, "VersionId": "v1", "SecretString": ""}), KEY, NOW)


def test_a_secret_with_only_bytes_has_no_text_value(client):
    client.create_secret(Name=KEY, SecretBinary=b"\x00\x01")
    with pytest.raises(SecretMissing, match=f"^{KEY} has no value.$"):
        fetch(client, KEY, NOW)


class Refusing:
    """A store that refuses every read, as one would without permission."""

    def __init__(self, code):
        self.code, self.calls = code, 0

    def get_secret_value(self, **asked):
        self.calls += 1
        raise ClientError({"Error": {"Code": self.code, "Message": "User is not authorized"}}, "GetSecretValue")


def test_any_other_refusal_names_its_code_only():
    with pytest.raises(SecretMissing) as refused:
        fetch(Refusing("AccessDeniedException"), KEY, NOW)
    assert str(refused.value) == f"{KEY} could not be read: AccessDeniedException."
    assert "not authorized" not in "".join(traceback.format_exception(refused.value))


class Silent:
    """A store whose refusal carries no error code."""

    def get_secret_value(self, **asked):
        raise ClientError({}, "GetSecretValue")


class Unreachable:
    """A store the client cannot reach, or cannot sign in to."""

    def __init__(self, error):
        self.error = error

    def get_secret_value(self, **asked):
        raise self.error


def test_a_store_that_cannot_be_reached_is_a_missing_secret_by_name():
    for error, kind in (
        (
            EndpointConnectionError(endpoint_url="https://secretsmanager.eu-west-2.amazonaws.com"),
            "EndpointConnectionError",
        ),
        (NoCredentialsError(), "NoCredentialsError"),
    ):
        with pytest.raises(Exception) as refused:
            fetch(Unreachable(error), KEY, NOW)
        assert isinstance(refused.value, SecretMissing), type(refused.value).__name__
        assert str(refused.value) == f"{KEY} could not be read: {kind}."
        assert refused.value.__cause__ is None and refused.value.__suppress_context__


def test_a_refusal_with_no_code_says_unknown():
    with pytest.raises(SecretMissing, match=r"could not be read: unknown\.$"):
        fetch(Silent(), KEY, NOW)


# cached: served while young, read again when old, never served stale.


def test_a_young_secret_is_served_from_the_cache(client):
    put(client, KEY, "sk-test-one")
    cache = {}
    first = cached(cache, client, KEY, NOW, TTL)
    client.put_secret_value(SecretId=KEY, SecretString="sk-test-two")
    again = cached(cache, client, KEY, NOW + TTL - timedelta(seconds=1), TTL)
    assert again is first and again.value.get_secret_value() == "sk-test-one"


def test_a_secret_as_old_as_the_ttl_is_read_again(client):
    put(client, KEY, "sk-test-one")
    cache = {}
    cached(cache, client, KEY, NOW, TTL)
    client.put_secret_value(SecretId=KEY, SecretString="sk-test-two")
    again = cached(cache, client, KEY, NOW + TTL, TTL)
    assert again.value.get_secret_value() == "sk-test-two" and again.fetched_at == NOW + TTL
    assert cache[KEY] is again


def test_the_cache_keeps_each_secret_by_its_own_name(client):
    put(client, KEY, "sk-test-one")
    put(client, PASSWORD, "acme-demo-not-a-real-password")
    cache = {}
    cached(cache, client, KEY, NOW, TTL)
    cached(cache, client, PASSWORD, NOW, TTL)
    assert cache[KEY].value.get_secret_value() == "sk-test-one"
    assert cache[PASSWORD].value.get_secret_value() == "acme-demo-not-a-real-password"


def test_an_expired_secret_is_not_served_when_the_store_fails():
    old = Secret(name=KEY, version_id="v1", value="sk-test-one", fetched_at=NOW - TTL)
    cache = {KEY: old}
    refusing = Refusing("ServiceUnavailable")
    with pytest.raises(SecretMissing, match="could not be read: ServiceUnavailable"):
        cached(cache, refusing, KEY, NOW, TTL)
    assert refusing.calls == 1


def test_a_young_secret_does_not_touch_the_store():
    young = Secret(name=KEY, version_id="v1", value="sk-test-one", fetched_at=NOW)
    refusing = Refusing("ServiceUnavailable")
    assert cached({KEY: young}, refusing, KEY, NOW + timedelta(minutes=1), TTL) is young
    assert refusing.calls == 0


# load_secrets: every secret at start-up, or every reason at once.


def test_every_secret_is_read_at_start_up(client):
    put(client, KEY, "sk-test-one")
    put(client, PASSWORD, "acme-demo-not-a-real-password")
    found = load_secrets(client, NAMES, NOW)
    assert list(found) == list(NAMES) and found[PASSWORD].value.get_secret_value() == "acme-demo-not-a-real-password"


def test_start_up_names_every_missing_secret_in_order(client):
    with pytest.raises(StartupError) as refused:
        load_secrets(client, NAMES, NOW)
    assert str(refused.value) == f"{KEY} is not in the secret store.\n{PASSWORD} is not in the secret store."
    assert refused.value.__cause__ is None and refused.value.__context__ is None


def test_start_up_reads_past_a_missing_secret(client):
    put(client, PASSWORD, "acme-demo-not-a-real-password")
    with pytest.raises(StartupError) as refused:
        load_secrets(client, NAMES, NOW)
    assert str(refused.value) == f"{KEY} is not in the secret store."
    assert "acme-demo-not-a-real-password" not in "".join(traceback.format_exception(refused.value))


# child_environment: a child process gets no secret.


def test_a_child_gets_no_secret_and_no_aws_setting():
    environ = {
        "PATH": "/usr/bin",
        "INTAKE_MODEL_API_KEY": "sk-test-one",
        "intake_signing_secret": "x",
        "GITHUB_TOKEN": "t",
        "DB_PASSWORD": "p",
        "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI": "/v2/credentials/invented",
        "aws_region": "eu-west-2",
        "LANG": "en_GB.UTF-8",
        "INTAKE_DATABASE_URL": "postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example/intake",
        "INTAKE_MODEL_HOST": "https://models.acme-law.example",
        "INTAKE_KEYS_DIR": "/run/keys",
    }
    assert child_environment(environ) == {
        "PATH": "/usr/bin",
        "LANG": "en_GB.UTF-8",
        "INTAKE_MODEL_HOST": "https://models.acme-law.example",
        "INTAKE_KEYS_DIR": "/run/keys",
    }


def test_a_url_with_a_user_but_no_password_is_kept():
    environ = {"INTAKE_REPORTS_URL": "https://reports@files.acme-law.example/intake", "TZ": "Europe/London"}
    assert child_environment(environ) == environ


def test_the_parents_environment_is_not_changed():
    environ = {"PATH": "/usr/bin", "INTAKE_MODEL_API_KEY": "sk-test-one"}
    child_environment(environ)
    assert environ == {"PATH": "/usr/bin", "INTAKE_MODEL_API_KEY": "sk-test-one"}
