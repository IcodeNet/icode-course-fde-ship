"""Step 3.1: the intake service's secrets read from AWS Secrets Manager at start-up, by name and version, cached for a
while, and never handed to a child process.

Everything here plays Secrets Manager in memory with moto: no AWS account, no network and no key. Run it with
`python main.py`.
"""

import os
import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3  # type: ignore[import-untyped]
from botocore.exceptions import BotoCoreError, ClientError  # type: ignore[import-untyped]
from pydantic import AwareDatetime, BaseModel, SecretStr

# AWS's London region, where the firm keeps everything (step 1.2).
REGION = "eu-west-2"
# The secrets the intake service needs, by the name each has in the store.
NAMES = ("acme-law/intake/model-api-key", "acme-law/intake/database-password")
# A setting whose name ends in one of these words holds a secret, as in Module 0.
SECRET_WORDS = frozenset({"KEY", "TOKEN", "SECRET", "PASSWORD"})
# The AWS SDKs read their own settings from names that start with this: credentials, or where to fetch the running
# task's credentials (AWS_CONTAINER_CREDENTIALS_RELATIVE_URI on ECS).
AWS_SETTINGS = "AWS_"
# A URL with a password in it, scheme://user:password@host (step 1.5).
URL_PASSWORD = re.compile(r"://[^/:@\s]*:[^/@\s]+@")


class Secret(BaseModel):
    """One secret as the store gave it: its name, the version it came from, its value and when it was read. The value
    is a SecretStr, so printing a Secret, or logging it, shows ********** instead."""

    name: str
    version_id: str
    value: SecretStr
    fetched_at: AwareDatetime


class SecretMissing(Exception):
    """A secret the service needs could not be read. The message names the secret, never a value."""


class StartupError(Exception):
    """The service refuses to start: one line per secret it could not read."""


def store() -> Any:
    """A Secrets Manager client for the region. The credentials are the example pair from AWS's own documentation:
    moto and LocalStack accept anything, and a real service never uses a key at all (it runs with its platform's
    role, as the lesson explains)."""
    return boto3.client(
        "secretsmanager",
        region_name=REGION,
        aws_access_key_id="AKIAIOSFODNN7EXAMPLE",
        aws_secret_access_key="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    )


def fetch(client: Any, name: str, now: datetime) -> Secret:
    """The current version of secret `name`, read from the store at `now`.

    It asks for the version with the staging label AWSCURRENT (get_secret_value with VersionStage="AWSCURRENT") and
    keeps the VersionId the store answers with. Raises SecretMissing, with no other exception chained, when:
    - the store has no such secret (the error code ResourceNotFoundException): "<name> is not in the secret store.";
    - the store refuses for any other reason: "<name> could not be read: <the error's code>.";
    - the store cannot be reached or asked at all (botocore's own errors, such as EndpointConnectionError or
      NoCredentialsError): "<name> could not be read: <the error's class name>.";
    - the secret has no text value, or an empty one: "<name> has no value."
    Never an empty string in place of a secret.
    """
    try:
        answer = client.get_secret_value(SecretId=name, VersionStage="AWSCURRENT")
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code", "unknown")
        if code == "ResourceNotFoundException":
            raise SecretMissing(f"{name} is not in the secret store.") from None
        raise SecretMissing(f"{name} could not be read: {code}.") from None
    except BotoCoreError as error:
        raise SecretMissing(f"{name} could not be read: {type(error).__name__}.") from None
    value = answer.get("SecretString")
    if not value:
        raise SecretMissing(f"{name} has no value.")
    return Secret(name=name, version_id=answer["VersionId"], value=SecretStr(value), fetched_at=now)


def cached(cache: dict[str, Secret], client: Any, name: str, now: datetime, ttl: timedelta) -> Secret:
    """Secret `name` from `cache` while it is younger than `ttl`, or read again from the store and kept in `cache`.

    A secret read at fetched_at is served from the cache while now - fetched_at < ttl. At `ttl` or older it is read
    again; when that read fails, the SecretMissing goes to the caller and the old value is not served, because after
    a rotation (step 3.2) the old value may already be revoked.
    """
    kept = cache.get(name)
    if kept is not None and now - kept.fetched_at < ttl:
        return kept
    cache[name] = fetch(client, name, now)
    return cache[name]


def load_secrets(client: Any, names: tuple[str, ...], now: datetime) -> dict[str, Secret]:
    """Every secret the service needs, read at start-up, by name.

    Reads every name, even after one fails, and raises StartupError with one SecretMissing message per line, in the
    order of `names`, when any is missing, with no other exception chained. The service then refuses to start with
    every reason at once, as step 1.2's start-up does.
    """
    found: dict[str, Secret] = {}
    problems: list[str] = []
    for name in names:
        try:
            found[name] = fetch(client, name, now)
        except SecretMissing as error:
            problems.append(str(error))
    if problems:
        raise StartupError("\n".join(problems))
    return found


def child_environment(environ: Mapping[str, str]) -> dict[str, str]:
    """The environment to give a child process, such as a tool that turns an uploaded PDF into text: a copy of
    `environ` without its secrets and without the AWS SDK's own settings, which can hold credentials or say where to
    fetch them.

    Left out: a name whose last part after "_" is in SECRET_WORDS (in any case), a name that starts with AWS_SETTINGS
    (in any case), and any value that holds a password in a URL (URL_PASSWORD). Everything else is kept as it is, in
    the same order.
    """
    kept: dict[str, str] = {}
    for name, value in environ.items():
        upper = name.upper()
        if upper.split("_")[-1] in SECRET_WORDS or upper.startswith(AWS_SETTINGS) or URL_PASSWORD.search(value):
            continue
        kept[name] = value
    return kept


def demo() -> None:
    """Read the two secrets from a store played in memory, then show what a child process would get."""
    from moto import mock_aws

    os.environ.setdefault("MOTO_ACCOUNT_ID", "000000000000")
    with mock_aws():
        client = store()
        client.create_secret(Name=NAMES[0], SecretString="sk-test-invented-model-key")
        now = datetime(2027, 1, 18, 9, 0, tzinfo=UTC)
        try:
            load_secrets(client, NAMES, now)
        except StartupError as error:
            print("Start-up refused:", error)
        client.create_secret(Name=NAMES[1], SecretString="acme-demo-not-a-real-password")
        secrets = load_secrets(client, NAMES, now)
        for secret in secrets.values():
            print(f"{secret.name}: version {secret.version_id[:8]}…, value {secret.value}")
    environ = {"PATH": "/usr/bin", "INTAKE_MODEL_API_KEY": "sk-test-invented", "AWS_REGION": REGION, "LANG": "en_GB"}
    print("A child process gets:", sorted(child_environment(environ)))


if __name__ == "__main__":
    demo()
