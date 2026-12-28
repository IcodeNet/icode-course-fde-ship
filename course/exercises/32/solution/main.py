"""Step 3.2: rotating the model key without one failed request. During a rotation two keys are valid; the service
moves to the new one as its caches expire; the old one is revoked only when nothing can still be using it.

Everything here plays Secrets Manager in memory with moto, and the model provider with a small class: no AWS
account, no provider and no network. Run it with `python main.py`.
"""

import os
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3  # type: ignore[import-untyped]

REGION = "eu-west-2"
NAME = "acme-law/intake/model-api-key"


class RotationError(Exception):
    """A rotation step cannot go ahead. The message names the secret, never a value."""


def store() -> Any:
    """A Secrets Manager client for the region, with AWS's documentation example key pair (step 3.1)."""
    return boto3.client(
        "secretsmanager",
        region_name=REGION,
        aws_access_key_id="AKIAIOSFODNN7EXAMPLE",
        aws_secret_access_key="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    )


def stages(client: Any, name: str) -> dict[str, list[str]]:
    """Each version id of a secret with its staging labels, as describe_secret's VersionIdsToStages gives them."""
    found: dict[str, list[str]] = client.describe_secret(SecretId=name).get("VersionIdsToStages", {})
    return found


class Provider:
    """The model provider, played in memory: it issues keys, accepts the ones that are valid, and remembers when each
    was last used, as a provider's key-usage page does. Every key it makes is invented."""

    def __init__(self) -> None:
        self.valid: set[str] = set()
        self.last_used: dict[str, datetime] = {}

    def create_key(self) -> str:
        key = "sk-test-" + secrets.token_hex(8)
        self.valid.add(key)
        return key

    def call(self, key: str, at: datetime) -> bool:
        """One request with `key`: True when the provider accepts it."""
        if key not in self.valid:
            return False
        self.last_used[key] = at
        return True

    def revoke(self, key: str) -> None:
        self.valid.discard(key)


class Instance:
    """One copy of the intake service, which keeps the model key for `ttl` as step 3.1's cache does."""

    def __init__(self, client: Any, ttl: timedelta) -> None:
        self.client, self.ttl = client, ttl
        self.key: str | None = None
        self.fetched_at: datetime | None = None

    def current_key(self, now: datetime) -> str:
        if self.key is None or self.fetched_at is None or now - self.fetched_at >= self.ttl:
            answer = self.client.get_secret_value(SecretId=NAME, VersionStage="AWSCURRENT")
            self.key, self.fetched_at = answer["SecretString"], now
        return self.key


def start_rotation(client: Any, name: str, make_value: Callable[[], str]) -> str:
    """Rotation's first step (createSecret): make a new value with `make_value`, store it as the AWSPENDING version
    of `name`, and return its version id.

    When a version already has AWSPENDING and not AWSCURRENT, a rotation is already in progress: return that version's
    id, and neither call `make_value` nor store anything. So running the step twice never makes a second key at the
    provider, nor a second pending version. (After a finished rotation, AWSPENDING may stay on the current version;
    that one does not count.)
    """
    for version, labels in stages(client, name).items():
        if "AWSPENDING" in labels and "AWSCURRENT" not in labels:
            return version
    answer = client.put_secret_value(SecretId=name, SecretString=make_value(), VersionStages=["AWSPENDING"])
    return str(answer["VersionId"])


def finish_rotation(client: Any, name: str) -> str:
    """Rotation's last step (finishSecret): move AWSCURRENT from the current version to the pending one, and return
    the pending version's id. Secrets Manager then puts AWSPREVIOUS on the version that was current.

    It moves AWSCURRENT only, with update_secret_version_stage, and leaves AWSPENDING alone, as AWS asks. Raises
    RotationError "<name> has no rotation in progress." when no version has AWSPENDING without AWSCURRENT.
    """
    found = stages(client, name)
    pending = [version for version, labels in found.items() if "AWSPENDING" in labels and "AWSCURRENT" not in labels]
    current = [version for version, labels in found.items() if "AWSCURRENT" in labels]
    if not pending:
        raise RotationError(f"{name} has no rotation in progress.")
    client.update_secret_version_stage(
        SecretId=name, VersionStage="AWSCURRENT", MoveToVersionId=pending[0], RemoveFromVersionId=current[0]
    )
    return pending[0]


def revoke_refusal(switched_at: datetime, now: datetime, ttl: timedelta, last_used: datetime | None) -> str | None:
    """Why the old key may not be revoked at `now`, or None when it may.

    The new key became AWSCURRENT at `switched_at`, and every copy of the service reads the store again within `ttl`,
    so a copy may use the old key until switched_at + ttl. `last_used` is when the provider last saw the old key.
    - Before switched_at + ttl: "Not yet: a copy of the service may hold the old key until <switched_at + ttl,
      ISO 8601>."
    - The old key used at or after switched_at + ttl: "The old key was used at <last_used, ISO 8601>, after every
      cache should have moved; find what still uses it before revoking." Something other than the service, such as a
      forgotten script, still holds it.
    """
    moved = switched_at + ttl
    if now < moved:
        return f"Not yet: a copy of the service may hold the old key until {moved.isoformat()}."
    if last_used is not None and last_used >= moved:
        return (
            f"The old key was used at {last_used.isoformat()}, after every cache should have moved; "
            "find what still uses it before revoking."
        )
    return None


def demo() -> None:
    """A whole rotation with three copies of the service calling the provider every minute."""
    from moto import mock_aws

    os.environ.setdefault("MOTO_ACCOUNT_ID", "000000000000")
    ttl, start = timedelta(minutes=5), datetime(2027, 1, 18, 9, 0, tzinfo=UTC)
    provider = Provider()
    with mock_aws():
        client = store()
        old = provider.create_key()
        client.create_secret(Name=NAME, SecretString=old)
        copies = [Instance(client, ttl) for _ in range(3)]
        failures, switched = 0, start + timedelta(minutes=2)
        for minute in range(15):
            now = start + timedelta(minutes=minute)
            if now == start + timedelta(minutes=1):
                start_rotation(client, NAME, provider.create_key)
            if now == switched:
                finish_rotation(client, NAME)
            if revoke_refusal(switched, now, ttl, provider.last_used.get(old)) is None and old in provider.valid:
                provider.revoke(old)
                print(f"{now:%H:%M} the old key is revoked.")
            failures += sum(not provider.call(copy.current_key(now), now) for copy in copies)
        print(f"Requests that failed during the rotation: {failures}.")


if __name__ == "__main__":
    demo()
