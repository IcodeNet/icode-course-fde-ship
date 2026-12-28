"""Tests for step 5.1. Recorded plans and plans written here, read as data: no Terraform, no cloud and no network."""

import pytest

from main import KINDS, changes, destroy_problems, kind, load, variables


def resource(address, actions, mode="managed", **change):
    type_ = address.split(".")[-2] if mode == "managed" else address.split(".")[1]
    return {"address": address, "mode": mode, "type": type_, "change": {"actions": actions, **change}}


def plan(*resources, **values):
    return {"resource_changes": list(resources), "variables": {name: {"value": v} for name, v in values.items()}}


# kind: one word for each list of actions.


@pytest.mark.parametrize("word", ["create", "update", "delete", "read", "no-op"])
def test_a_single_action_is_its_own_kind(word):
    assert kind([word]) == word


def test_a_delete_and_a_create_in_either_order_is_a_replace():
    assert kind(["delete", "create"]) == "replace"
    assert kind(["create", "delete"]) == "replace"


@pytest.mark.parametrize("actions", [[], ["destroy"], ["create", "update"], ["delete", "delete"], ["update", "create"]])
def test_any_other_list_is_refused(actions):
    with pytest.raises(ValueError, match="Unknown actions"):
        kind(actions)


# changes: what the plan does, by kind.


def test_the_recorded_plan_by_kind():
    assert changes(load("plan.json")) == {
        "create": ["aws_subnet.private_b", "aws_vpc_security_group_ingress_rule.offices_https"],
        "update": ["aws_db_instance.intake"],
        "replace": [],
        "delete": ["aws_iam_role.pilot_deploy"],
    }


def test_the_kinds_are_listed_in_order_even_when_empty():
    assert list(changes(plan())) == list(KINDS) == ["create", "update", "replace", "delete"]
    assert changes({}) == {name: [] for name in KINDS}


def test_a_replace_is_not_an_update():
    found = changes(plan(resource("aws_db_instance.intake", ["delete", "create"])))
    assert found["replace"] == ["aws_db_instance.intake"] and found["update"] == [] and found["delete"] == []


def test_reads_no_ops_and_data_sources_are_left_out():
    found = changes(
        plan(
            resource("aws_vpc.intake", ["no-op"]),
            resource("data.aws_caller_identity.current", ["read"], mode="data"),
            resource("aws_subnet.a", ["create"]),
        )
    )
    assert found == {"create": ["aws_subnet.a"], "update": [], "replace": [], "delete": []}


def test_addresses_keep_the_plans_order():
    found = changes(plan(resource("aws_subnet.b", ["create"]), resource("aws_subnet.a", ["create"])))
    assert found["create"] == ["aws_subnet.b", "aws_subnet.a"]


# variables: the values the plan was made with.


def test_the_recorded_plans_variables():
    assert variables(load("plan.json")) == {
        "region": "eu-west-2",
        "environment": "production",
        "office_networks": ["198.51.100.0/27", "203.0.113.16/28"],
    }


def test_a_plan_with_no_variables_has_none():
    assert variables({}) == {}
    assert variables(plan(region="uksouth")) == {"region": "uksouth"}


# destroy_problems: a plan that destroys a database is refused.


def test_the_weeks_plan_destroys_no_database():
    assert destroy_problems(load("plan.json")) == []


def test_the_restore_plan_replaces_the_database_and_says_why():
    assert destroy_problems(load("plan-restore.json")) == [
        "aws_db_instance.intake would be destroyed and replaced by a new database restored from its backups, losing "
        "everything written since the restore time; restore into a new instance instead."
    ]


def test_a_change_inside_a_restore_block_is_a_restore_too():
    # Changing the time inside an existing restore block writes a path into the block: the pilot's afternoon again.
    found = destroy_problems(
        plan(
            resource(
                "aws_db_instance.intake",
                ["delete", "create"],
                replace_paths=[["tags", "owner"], ["restore_to_point_in_time", 0, "restore_time"]],
            )
        )
    )
    assert found == [
        "aws_db_instance.intake would be destroyed and replaced by a new database restored from its backups, losing "
        "everything written since the restore time; restore into a new instance instead."
    ]


def test_a_path_that_only_starts_with_the_same_letters_is_not_a_restore():
    found = destroy_problems(
        plan(resource("aws_db_instance.intake", ["delete", "create"], replace_paths=[["restore_to_point_in_time_x"]]))
    )
    assert found == [
        "aws_db_instance.intake would be destroyed and created again, empty, because restore_to_point_in_time_x "
        "cannot change in place."
    ]


def test_a_database_deleted_is_named():
    found = destroy_problems(plan(resource("aws_rds_cluster.intake", ["delete"])))
    assert found == ["aws_rds_cluster.intake would be destroyed, and the data in it with it."]


def test_a_replace_in_either_order_with_or_without_paths_is_named():
    found = destroy_problems(
        plan(
            resource("azurerm_postgresql_flexible_server.intake", ["create", "delete"]),
            resource("aws_db_instance.reports", ["delete", "create"], replace_paths=[["engine"], ["tags", "owner"]]),
        )
    )
    assert found == [
        "azurerm_postgresql_flexible_server.intake would be destroyed and created again, empty.",
        "aws_db_instance.reports would be destroyed and created again, empty, because engine, tags.owner cannot "
        "change in place.",
    ]


def test_a_database_updated_created_or_read_is_fine():
    found = destroy_problems(
        plan(
            resource("aws_db_instance.intake", ["update"]),
            resource("aws_db_instance.reports", ["create"]),
            resource("aws_db_instance.old", ["no-op"]),
            resource("data.aws_db_instance.intake", ["read"], mode="data"),
        )
    )
    assert found == []


def test_a_data_source_is_never_destroyed_whatever_its_type():
    # Terraform only reads a data source, so even a delete in its entry destroys nothing.
    found = destroy_problems(plan(resource("data.aws_db_instance.intake", ["delete"], mode="data")))
    assert found == []


def test_other_resources_destroyed_are_not_a_database_problem():
    found = destroy_problems(
        plan(resource("aws_iam_role.pilot", ["delete"]), resource("aws_subnet.a", ["delete", "create"]))
    )
    assert found == []
