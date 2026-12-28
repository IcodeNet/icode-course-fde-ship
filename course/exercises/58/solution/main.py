"""Step 5.5: encryption and keeping data only as long as needed. Every store of client data is encrypted with the
firm's own key, and an enquiry the firm did not take on is deleted the firm's policy's number of days after the
decision, counted in UK days; the audit log is kept.

Everything here reads a recorded plan and recorded records beside this one, with the standard library's zoneinfo.
No Terraform, no cloud and no network. Run it with `python main.py`.
"""

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel

HERE = Path(__file__).parent

# The firm's own key in AWS KMS (Key Management Service), in London: a customer managed key, which the firm can
# rotate, audit and switch off. The id is invented.
FIRM_KEY = "arn:aws:kms:eu-west-2:000000000000:key/1f2e3d4c-5b6a-4978-8695-a4b3c2d1e0f9"
# Days after the decision that an enquiry the firm did not take on is kept, from the firm's retention policy.
RETENTION_DAYS = 30
# The UK's time zone: GMT in winter, BST (an hour ahead) in summer. The policy counts UK calendar days.
UK = ZoneInfo("Europe/London")


class Record(BaseModel):
    """One thing the service keeps: an enquiry, or an entry of the audit log (step 4.5). `status` and `decided_at`
    are an enquiry's: open, taken on, or declined (the firm did not take the matter on), and when that was
    decided."""

    kind: Literal["enquiry", "audit"]
    id: str
    status: Literal["open", "taken-on", "declined"] | None = None
    decided_at: AwareDatetime | None = None


def load(name: str) -> Any:
    """A recorded file beside this one."""
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def records(name: str) -> list[Record]:
    """The records in a recorded file beside this one, in the file's order."""
    return [Record.model_validate(entry) for entry in load(name)["records"]]


def in_plan(plan: dict[str, Any], type_: str) -> list[tuple[str, dict[str, Any]]]:
    """(address, settings after the plan) for each managed resource of `type_` the plan leaves in place."""
    return [
        (change["address"], change["change"]["after"])
        for change in plan.get("resource_changes") or []
        if change.get("mode") == "managed" and change.get("type") == type_ and change["change"].get("after") is not None
    ]


def first(blocks: Any) -> dict[str, Any]:
    """The first block of a nested block (a list in the plan), or {} when there is none."""
    return dict(blocks[0]) if isinstance(blocks, list) and blocks and isinstance(blocks[0], dict) else {}


def key_of(type_: str, after: dict[str, Any]) -> str | None:
    """The KMS key a store of client data is encrypted with, or None when it is not encrypted with a KMS key that
    the plan names:
    - aws_db_instance: `kms_key_id`, when `storage_encrypted` is true;
    - aws_s3_bucket_server_side_encryption_configuration: the first `rule`'s first
      `apply_server_side_encryption_by_default`'s `kms_master_key_id`, when its `sse_algorithm` is "aws:kms" or
      "aws:kms:dsse" ("AES256" is S3's own key, not the firm's);
    - aws_dynamodb_table: the first `server_side_encryption`'s `kms_key_arn`, when its `enabled` is true;
    - aws_cloudwatch_log_group: `kms_key_id`.
    Any other type: None."""
    if type_ == "aws_db_instance":
        return str(after["kms_key_id"]) if after.get("storage_encrypted") and after.get("kms_key_id") else None
    if type_ == "aws_s3_bucket_server_side_encryption_configuration":
        default = first(first(after.get("rule")).get("apply_server_side_encryption_by_default"))
        if default.get("sse_algorithm") in ("aws:kms", "aws:kms:dsse") and default.get("kms_master_key_id"):
            return str(default["kms_master_key_id"])
        return None
    if type_ == "aws_dynamodb_table":
        encryption = first(after.get("server_side_encryption"))
        return str(encryption["kms_key_arn"]) if encryption.get("enabled") and encryption.get("kms_key_arn") else None
    if type_ == "aws_cloudwatch_log_group":
        return str(after["kms_key_id"]) if after.get("kms_key_id") else None
    return None


# The types key_of reads: the stores of client data the firm's policy says must use its own key.
STORES = (
    "aws_db_instance",
    "aws_s3_bucket_server_side_encryption_configuration",
    "aws_dynamodb_table",
    "aws_cloudwatch_log_group",
)


def encryption_problems(plan: dict[str, Any]) -> list[str]:
    """Each store of client data (STORES) in the plan, in the plan's order, not encrypted with FIRM_KEY: "<address>
    is not encrypted with the firm's own key." when key_of gives None, and "<address> is encrypted with <key>, not
    the firm's own key." when it gives another key."""
    problems = []
    for change in plan.get("resource_changes") or []:
        after = change["change"].get("after")
        if change.get("mode") != "managed" or change.get("type") not in STORES or after is None:
            continue
        key = key_of(change["type"], after)
        if key is None:
            problems.append(f"{change['address']} is not encrypted with the firm's own key.")
        elif key != FIRM_KEY:
            problems.append(f"{change['address']} is encrypted with {key}, not the firm's own key.")
    return problems


def deletion_date(decided_at: datetime) -> date:
    """The UK calendar day an enquiry decided at `decided_at` is deleted on: the UK date of the decision, plus
    RETENTION_DAYS days. `decided_at` must be aware (have a time zone), or the computer's own zone would be guessed:
    ValueError("decided_at has no time zone") otherwise."""
    if decided_at.tzinfo is None or decided_at.utcoffset() is None:
        raise ValueError("decided_at has no time zone")
    return decided_at.astimezone(UK).date() + timedelta(days=RETENTION_DAYS)


def due_for_deletion(kept: list[Record], now: datetime) -> list[str]:
    """The ids of the records to delete at `now`, in the given order: each enquiry that is "declined", with a
    `decided_at`, whose deletion_date is on or before the UK date of `now`. An open or taken-on enquiry is kept,
    and so is every audit entry, whatever its age: the audit log has its own retention, and an entry that an
    enquiry was deleted is part of it. `now` must be aware (have a time zone): ValueError("now has no time zone")
    otherwise."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now has no time zone")
    today = now.astimezone(UK).date()
    return [
        record.id
        for record in kept
        if record.kind == "enquiry"
        and record.status == "declined"
        and record.decided_at is not None
        and deletion_date(record.decided_at) <= today
    ]


def demo() -> None:
    """The firm's plan, then the records to delete on the morning of 30 July 2027."""
    for line in encryption_problems(load("plan.json")) or ["Every store uses the firm's own key."]:
        print(line)
    now = datetime(2027, 7, 30, 9, 0, tzinfo=UK)
    print("To delete on", now.date(), ":", due_for_deletion(records("records.json"), now) or "nothing")


if __name__ == "__main__":
    demo()
