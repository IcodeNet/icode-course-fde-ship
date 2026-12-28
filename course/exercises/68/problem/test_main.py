"""Tests for step 6.5. The drill's logs, the handover lists and step 6.4's runbook, and ones written here, read as
data: no database, no cloud and no network."""

from datetime import timedelta

import pytest

from main import RPO, RTO, drill_problems, handover_problems, in_words, is_firms, load

RUNBOOK = load("runbook.json")
DRILL = load("drill.json")


def drill(**changes):
    return {**DRILL, **changes}


def handover(things=(), tried=()):
    return {"things": list(things), "tried": list(tried)}


def runbook(*tasks):
    return {"entries": [{"task": task} for task in tasks]}


# in_words: a span for a person.


@pytest.mark.parametrize(
    ("span", "words"),
    [
        (timedelta(hours=2), "2 hours"),
        (timedelta(hours=1, minutes=21), "1 hour 21 minutes"),
        (timedelta(minutes=1), "1 minute"),
        (timedelta(0), "0 minutes"),
        (timedelta(hours=2, seconds=30), "2 hours 30 seconds"),
        (timedelta(minutes=1, seconds=1), "1 minute 1 second"),
    ],
)
def test_a_span_in_words(span, words):
    assert in_words(span) == words


# drill_problems: the restore against the firm's targets.


def test_the_firms_drill_meets_its_targets():
    assert drill_problems(DRILL) == []


def test_the_pilots_restore_fails_on_every_count():
    assert drill_problems(load("drill-pilot.json")) == [
        "The drill restored into the live database (acme-law-intake); restore into a new instance.",
        "The service was back after 3 hours 40 minutes, over the firm's recovery time objective of 2 hours.",
        "The restore lost 15 hours of data, over the firm's recovery point objective of 15 minutes.",
        "audit_entries is missing from the restored database.",
    ]


def test_the_time_runs_from_the_failure_until_the_service_is_checked():
    # Requested at 10:06 and available at 10:48 look quick; checked at 12:01 is 2 hours 1 minute after the failure.
    found = drill_problems(drill(checked_at="2027-02-10T12:01:00+00:00"))
    assert found == ["The service was back after 2 hours 1 minute, over the firm's recovery time objective of 2 hours."]
    assert drill_problems(drill(checked_at="2027-02-10T12:00:00+00:00")) == []


def test_seconds_over_the_target_are_shown():
    found = drill_problems(drill(checked_at="2027-02-10T12:00:30+00:00"))
    assert found == [
        "The service was back after 2 hours 30 seconds, over the firm's recovery time objective of 2 hours."
    ]


def test_the_clock_starts_at_the_failure_not_at_the_request():
    found = drill_problems(drill(failure_at="2027-02-10T09:10:00+00:00", restore_point="2027-02-10T09:00:00+00:00"))
    assert found == [
        "The service was back after 2 hours 11 minutes, over the firm's recovery time objective of 2 hours."
    ]


def test_data_lost_is_counted_from_the_restore_point_to_the_failure():
    found = drill_problems(drill(restore_point="2027-02-10T09:44:00+00:00"))
    assert found == ["The restore lost 16 minutes of data, over the firm's recovery point objective of 15 minutes."]
    assert drill_problems(drill(restore_point="2027-02-10T09:45:00+00:00")) == []


def test_times_in_other_zones_are_compared_as_moments():
    # 11:21 in UTC is 12:21 in Paris: the same moment, so the same 1 hour 21 minutes.
    assert drill_problems(drill(checked_at="2027-02-10T12:21:00+01:00")) == []


def test_a_time_with_no_time_zone_is_refused():
    with pytest.raises(ValueError, match="checked_at has no time zone"):
        drill_problems(drill(checked_at="2027-02-10T11:21:00"))


def test_the_targets_can_be_given():
    assert drill_problems(DRILL, rto=timedelta(hours=1), rpo=RPO) == [
        "The service was back after 1 hour 21 minutes, over the firm's recovery time objective of 1 hour."
    ]
    assert drill_problems(DRILL, rto=RTO, rpo=timedelta(minutes=4)) == [
        "The restore lost 5 minutes of data, over the firm's recovery point objective of 4 minutes."
    ]


def test_every_table_is_counted():
    rows = {
        "backup": {"enquiries": 10, "decisions": 9, "audit_entries": 50},
        "restored": {"enquiries": 10, "decisions": 8},
    }
    assert drill_problems(drill(rows=rows)) == [
        "decisions has 8 rows, not the backup's 9.",
        "audit_entries is missing from the restored database.",
    ]


def test_an_extra_table_in_the_restore_is_not_a_loss():
    rows = {"backup": {"enquiries": 10}, "restored": {"enquiries": 10, "scratch": 3}}
    assert drill_problems(drill(rows=rows)) == []


# is_firms: whose address it is.


@pytest.mark.parametrize("email", ["priya.shah@acme-law.example", "Tom.Reid@ACME-LAW.example"])
def test_an_address_at_the_firm(email):
    assert is_firms(email)


@pytest.mark.parametrize(
    "email",
    ["sam.okafor@northgate-ai.example", "x@notacme-law.example", "@acme-law.example", "priya@acme-law.example.co", ""],
)
def test_an_address_elsewhere(email):
    assert not is_firms(email)


# handover_problems: owned by the firm, and run by the firm.


def test_the_firms_handover_passes():
    assert handover_problems(load("handover.json"), RUNBOOK) == []


def test_the_pilots_handover_is_refused():
    assert handover_problems(load("handover-pilot.json"), RUNBOOK) == [
        "GitHub organisation acme-law is owned by sam.okafor@northgate-ai.example, not by someone at the firm.",
        "Secret acme-law/intake/model-key is owned by sam.okafor@northgate-ai.example, not by someone at the firm.",
        "Nobody at the firm has run the runbook's 'roll back'.",
        "Nobody at the firm has run the runbook's 'add a user'.",
    ]


def test_an_account_still_owned_by_the_engineer_is_refused():
    things = [{"kind": "account", "name": "AWS account 000000000000", "owner": "sam.okafor@northgate-ai.example"}]
    assert handover_problems(handover(things), runbook()) == [
        "AWS account 000000000000 is owned by sam.okafor@northgate-ai.example, not by someone at the firm."
    ]


def test_an_entry_run_only_by_the_engineer_has_not_been_run_by_the_firm():
    tried = [
        {"task": "deploy", "by": "sam.okafor@northgate-ai.example"},
        {"task": "restore a backup", "by": "priya.shah@acme-law.example"},
    ]
    assert handover_problems(handover(tried=tried), runbook("deploy", "restore a backup")) == [
        "Nobody at the firm has run the runbook's 'deploy'."
    ]


def test_every_entry_of_the_runbook_needs_a_run():
    assert handover_problems(handover(), runbook("deploy", "answer x")) == [
        "Nobody at the firm has run the runbook's 'deploy'.",
        "Nobody at the firm has run the runbook's 'answer x'.",
    ]
