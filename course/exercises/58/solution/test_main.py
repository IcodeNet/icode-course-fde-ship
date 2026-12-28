"""Tests for step 5.5. A recorded plan and records, and plans written here: no Terraform, no cloud and no
network."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from main import (
    FIRM_KEY,
    RETENTION_DAYS,
    UK,
    Record,
    deletion_date,
    due_for_deletion,
    encryption_problems,
    key_of,
    load,
    records,
)

OTHER_KEY = "arn:aws:kms:eu-west-2:000000000000:key/00000000-0000-4000-8000-000000000000"


def resource(address, after, actions=("create",)):
    return {
        "address": address,
        "mode": "managed",
        "type": address.split(".")[-2],
        "change": {"actions": list(actions), "after": after},
    }


def plan(*resources):
    return {"resource_changes": list(resources)}


def s3(algorithm, key=None):
    default = {"sse_algorithm": algorithm}
    if key:
        default["kms_master_key_id"] = key
    return {"rule": [{"apply_server_side_encryption_by_default": [default]}]}


def declined(id_, at):
    return Record(kind="enquiry", id=id_, status="declined", decided_at=at)


# key_of and encryption_problems: the firm's own key on every store.


def test_each_store_reads_its_key_where_its_provider_keeps_it():
    assert key_of("aws_db_instance", {"storage_encrypted": True, "kms_key_id": FIRM_KEY}) == FIRM_KEY
    assert key_of("aws_s3_bucket_server_side_encryption_configuration", s3("aws:kms", FIRM_KEY)) == FIRM_KEY
    assert key_of("aws_s3_bucket_server_side_encryption_configuration", s3("aws:kms:dsse", FIRM_KEY)) == FIRM_KEY
    encryption = {"server_side_encryption": [{"enabled": True, "kms_key_arn": FIRM_KEY}]}
    assert key_of("aws_dynamodb_table", encryption) == FIRM_KEY
    assert key_of("aws_cloudwatch_log_group", {"kms_key_id": FIRM_KEY}) == FIRM_KEY


def test_no_firm_key_where_the_store_uses_the_services_own():
    assert key_of("aws_db_instance", {"storage_encrypted": False, "kms_key_id": FIRM_KEY}) is None
    assert key_of("aws_db_instance", {"storage_encrypted": True}) is None
    assert key_of("aws_s3_bucket_server_side_encryption_configuration", s3("AES256")) is None
    assert key_of("aws_s3_bucket_server_side_encryption_configuration", s3("AES256", FIRM_KEY)) is None
    assert key_of("aws_s3_bucket_server_side_encryption_configuration", {"rule": []}) is None
    assert (
        key_of("aws_dynamodb_table", {"server_side_encryption": [{"enabled": False, "kms_key_arn": FIRM_KEY}]}) is None
    )
    assert key_of("aws_dynamodb_table", {}) is None
    assert key_of("aws_cloudwatch_log_group", {"name": "/acme-law/intake"}) is None
    assert key_of("aws_s3_bucket", {"bucket": "acme-law-documents"}) is None


def test_the_firms_plan_leaves_the_log_group_on_amazons_key():
    assert encryption_problems(load("plan.json")) == [
        "aws_cloudwatch_log_group.intake is not encrypted with the firm's own key."
    ]


def test_another_key_is_named():
    found = encryption_problems(
        plan(resource("aws_db_instance.intake", {"storage_encrypted": True, "kms_key_id": OTHER_KEY}))
    )
    assert found == [f"aws_db_instance.intake is encrypted with {OTHER_KEY}, not the firm's own key."]


def test_every_store_type_is_checked_and_other_types_are_not():
    found = encryption_problems(
        plan(
            resource("aws_s3_bucket_server_side_encryption_configuration.documents", s3("AES256")),
            resource("aws_dynamodb_table.sessions", {}),
            resource("aws_kms_key.firm", {"description": "the key itself"}),
            resource("aws_db_instance.old", None, actions=("delete",)),
        )
    )
    assert found == [
        "aws_s3_bucket_server_side_encryption_configuration.documents is not encrypted with the firm's own key.",
        "aws_dynamodb_table.sessions is not encrypted with the firm's own key.",
    ]


# deletion_date: UK days.


def test_the_deletion_date_counts_from_the_uk_date_of_the_decision():
    assert RETENTION_DAYS == 30
    # 23:30 UTC on 30 June is 00:30 on 1 July in London (BST), so the UK date is 1 July.
    assert deletion_date(datetime(2027, 6, 30, 23, 30, tzinfo=UTC)) == date(2027, 7, 31)
    # In winter London is on GMT, the same as UTC.
    assert deletion_date(datetime(2027, 1, 31, 23, 30, tzinfo=UTC)) == date(2027, 3, 2)
    # A time written in another zone is the same moment.
    assert deletion_date(datetime(2027, 7, 1, 8, 30, tzinfo=timezone(timedelta(hours=9)))) == date(2027, 7, 31)


def test_a_decision_time_with_no_time_zone_is_refused():
    with pytest.raises(ValueError, match="decided_at has no time zone"):
        deletion_date(datetime(2027, 6, 30, 23, 30))


# due_for_deletion: declined enquiries only, on UK days, and never the audit log.


def test_the_recorded_records_on_the_morning_of_30_july():
    assert due_for_deletion(records("records.json"), datetime(2027, 7, 30, 9, 0, tzinfo=UK)) == ["E-1005"]


def test_an_enquiry_is_deleted_from_its_deletion_date_in_the_uk():
    kept = [declined("E-1001", datetime(2027, 6, 30, 23, 30, tzinfo=UTC))]
    # 23:30 UTC on 30 July is already 31 July in London.
    assert due_for_deletion(kept, datetime(2027, 7, 30, 23, 30, tzinfo=UTC)) == ["E-1001"]
    assert due_for_deletion(kept, datetime(2027, 7, 30, 22, 59, tzinfo=UTC)) == []
    assert due_for_deletion(kept, datetime(2027, 9, 1, 12, 0, tzinfo=UK)) == ["E-1001"]


def test_open_and_taken_on_enquiries_are_kept_whatever_their_age():
    old = datetime(2020, 1, 1, tzinfo=UTC)
    kept = [
        Record(kind="enquiry", id="E-1", status="taken-on", decided_at=old),
        Record(kind="enquiry", id="E-2", status="open"),
        Record(kind="enquiry", id="E-3", status="declined"),
    ]
    assert due_for_deletion(kept, datetime(2027, 7, 30, tzinfo=UTC)) == []


def test_the_audit_log_is_never_deleted_with_the_enquiries():
    old = datetime(2020, 1, 1, tzinfo=UTC)
    kept = [
        declined("E-1", old),
        Record(kind="audit", id="A-1", status="declined", decided_at=old),
        Record(kind="audit", id="A-2"),
    ]
    assert due_for_deletion(kept, datetime(2027, 7, 30, tzinfo=UTC)) == ["E-1"]


def test_records_keep_their_order():
    old = datetime(2027, 1, 1, tzinfo=UTC)
    assert due_for_deletion([declined("E-9", old), declined("E-2", old)], datetime(2027, 7, 30, tzinfo=UTC)) == [
        "E-9",
        "E-2",
    ]


def test_a_time_with_no_time_zone_is_refused():
    with pytest.raises(ValueError, match="no time zone"):
        due_for_deletion([], datetime(2027, 7, 30, 9, 0))
