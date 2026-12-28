"""Tests for step 2.4. A recorded deploy record read as data: no GitHub, no cloud and no network."""

import pytest

from main import Deploy, RollbackError, deploy_record, last_good, rollback_command, running

A, B, C, D = ("sha256:" + pair * 32 for pair in ("a1", "b2", "c3", "d4"))


def deploy(digest, at, status="succeeded", environment="production"):
    commit = digest[7:19] + "0" * 28
    return Deploy(environment=environment, commit=commit, digest=digest, run_id=1, at=at, status=status)


# running: what an environment runs now.


def test_the_latest_deploy_is_what_runs_whatever_its_status():
    record = deploy_record("deploys.json")
    assert running(record, "production").digest == D and running(record, "production").status == "failed"
    assert running(record, "staging").digest == D and running(record, "staging").status == "succeeded"


def test_running_goes_by_time_not_by_the_records_order():
    record = [deploy(B, "2027-01-13T15:00:00Z"), deploy(A, "2027-01-11T15:00:00Z")]
    assert running(record, "production").digest == B


def test_two_deploys_at_the_same_moment_go_by_run_id_not_by_the_records_order():
    first = deploy(A, "2027-01-11T15:00:00Z", status="failed").model_copy(update={"run_id": 7})
    later = deploy(B, "2027-01-11T15:00:00Z").model_copy(update={"run_id": 9})
    for record in ([first, later], [later, first]):
        assert running(record, "production").digest == B
    good = deploy(C, "2027-01-11T14:00:00Z")
    for record in ([good, first, later], [good, later, first]):
        assert last_good(record, "production").digest == C


def test_times_in_other_zones_are_compared_as_moments():
    record = [deploy(A, "2027-01-11T15:30:00+01:00"), deploy(B, "2027-01-11T15:00:00Z")]
    assert running(record, "production").digest == B


def test_an_environment_never_deployed_runs_nothing():
    assert running(deploy_record("deploys.json"), "preview") is None
    assert running([], "production") is None


# last_good: the latest earlier image that succeeded in this environment.


def test_the_record_rolls_production_back_to_the_last_image_that_succeeded_there():
    record = deploy_record("deploys.json")
    assert last_good(record, "production").digest == B
    assert last_good(record, "staging").digest == B


def test_a_release_that_failed_is_never_the_target():
    record = [
        deploy(A, "2027-01-10T10:00:00Z"),
        deploy(B, "2027-01-11T10:00:00Z", "failed"),
        deploy(C, "2027-01-12T10:00:00Z", "failed"),
    ]
    assert last_good(record, "production").digest == A


def test_a_running_release_that_succeeded_but_is_bad_goes_back_one():
    record = [deploy(A, "2027-01-10T10:00:00Z"), deploy(B, "2027-01-11T10:00:00Z")]
    assert last_good(record, "production").digest == A


def test_the_running_digest_is_skipped_even_when_it_succeeded_before():
    record = [
        deploy(A, "2027-01-09T10:00:00Z"),
        deploy(B, "2027-01-10T10:00:00Z"),
        deploy(B, "2027-01-11T10:00:00Z", "failed"),
    ]
    assert last_good(record, "production").digest == A


def test_only_this_environments_deploys_count():
    record = [
        deploy(A, "2027-01-09T10:00:00Z"),
        deploy(C, "2027-01-10T10:00:00Z", environment="staging"),
        deploy(B, "2027-01-11T10:00:00Z", "failed"),
    ]
    assert last_good(record, "production").digest == A
    assert last_good(record, "staging") is None


def test_the_target_is_before_the_running_release_in_time_not_in_the_file():
    record = [
        deploy(B, "2027-01-12T10:00:00Z", "failed"),
        deploy(C, "2027-01-11T10:00:00Z"),
        deploy(A, "2027-01-10T10:00:00Z"),
    ]
    assert last_good(record, "production").digest == C


def test_nothing_earlier_that_succeeded_means_no_target():
    assert last_good([deploy(A, "2027-01-10T10:00:00Z")], "production") is None
    assert last_good([deploy(A, "2027-01-10T10:00:00Z", "failed")], "production") is None
    assert last_good([], "production") is None


# rollback_command: the same pipeline, with an older digest.


def test_the_command_runs_the_rollback_workflow_with_the_target_digest():
    record = deploy_record("deploys.json")
    assert rollback_command(record, "production") == (
        f"gh workflow run rollback.yml -f environment=production -f digest={B} -f from={D}"
    )
    assert rollback_command(record, "staging") == (
        f"gh workflow run rollback.yml -f environment=staging -f digest={B} -f from={D}"
    )


def test_nothing_to_roll_back_or_nothing_to_roll_back_to_is_said_plainly():
    with pytest.raises(RollbackError, match=r"^Nothing runs in preview, so there is nothing to roll back\.$"):
        rollback_command(deploy_record("deploys.json"), "preview")
    only = [deploy(A, "2027-01-10T10:00:00Z", "failed")]
    with pytest.raises(RollbackError, match=r"^production has no earlier image that succeeded there; fix forward"):
        rollback_command(only, "production")
