"""Tests for step 5.2. A recorded plan and plans written here, read as data: no Terraform, no cloud and no network."""

import pytest

from main import load, model_problem, residency_problems, resource_regions

DECIDED = {"aws_iam_role.intake_task": "Holds no client data: a role is permissions only."}


def resource(address, after, actions=("create",), mode="managed"):
    type_ = address.split(".")[-2]
    return {"address": address, "mode": mode, "type": type_, "change": {"actions": list(actions), "after": after}}


def plan(*resources):
    return {"resource_changes": list(resources)}


# resource_regions: every region a resource keeps data in.


def test_a_resources_own_region_or_location():
    assert resource_regions({"region": "eu-west-2"}, "aws_db_instance") == ["eu-west-2"]
    assert resource_regions({"location": "uksouth"}, "azurerm_postgresql_flexible_server") == ["uksouth"]


def test_azures_display_name_is_read_as_its_programmatic_name():
    assert resource_regions({"location": "UK South"}, "azurerm_storage_account") == ["uksouth"]
    assert resource_regions({"location": "UK West"}, "azurerm_key_vault") == ["ukwest"]


def test_a_tables_replicas_are_regions_too():
    after = {"region": "eu-west-2", "replica": [{"region_name": "eu-west-1"}, {"region_name": "eu-west-2"}]}
    assert resource_regions(after, "aws_dynamodb_table") == ["eu-west-2", "eu-west-1"]


def test_a_geo_redundant_storage_account_keeps_a_copy_in_its_pair():
    for kind in ("GRS", "RAGRS", "GZRS", "RAGZRS"):
        after = {"location": "uksouth", "account_replication_type": kind}
        assert resource_regions(after, "azurerm_storage_account") == ["uksouth", "ukwest"], kind
    assert resource_regions({"location": "ukwest", "account_replication_type": "GRS"}, "azurerm_storage_account") == [
        "ukwest",
        "uksouth",
    ]
    for kind in ("LRS", "ZRS"):
        after = {"location": "uksouth", "account_replication_type": kind}
        assert resource_regions(after, "azurerm_storage_account") == ["uksouth"], kind


def test_no_region_gives_none():
    assert resource_regions({}, "aws_db_instance") == []
    assert resource_regions({"region": None, "location": ""}, "aws_db_instance") == []


# model_problem: where the model processes prompts.


@pytest.mark.parametrize(
    "sku", ["GlobalStandard", "GlobalProvisionedManaged", "GlobalBatch", "DataZoneStandard", "DataZoneBatch"]
)
def test_a_global_or_data_zone_deployment_may_process_prompts_outside_the_uk(sku):
    found = model_problem("azurerm_cognitive_deployment.extraction", {"sku": [{"name": sku, "capacity": 10}]})
    assert found == (
        f"azurerm_cognitive_deployment.extraction is a {sku} deployment, so prompts may be processed outside the UK; "
        "use Standard."
    )


@pytest.mark.parametrize(
    "sku", ["Developer", "DeveloperTier", "StandardPreview", "standard", "SomeTypeMicrosoftAddsLater"]
)
def test_a_developer_or_unknown_deployment_type_is_refused(sku):
    # Microsoft's Developer type processes prompts in any Azure region, with no data-residency guarantee. Only the
    # two types that stay in the geography pass, so a type added later is refused, not passed.
    found = model_problem("azurerm_cognitive_deployment.extraction", {"sku": [{"name": sku}]})
    assert found == (
        f"azurerm_cognitive_deployment.extraction is a {sku} deployment, so prompts may be processed outside the UK; "
        "use Standard."
    )


@pytest.mark.parametrize("after", [{}, {"sku": []}, {"sku": [{}]}, {"sku": [{"name": None}]}, {"sku": [{"name": ""}]}])
def test_a_deployment_with_no_type_is_refused(after):
    assert model_problem("azurerm_cognitive_deployment.extraction", after) == (
        "azurerm_cognitive_deployment.extraction has no deployment type (sku), so where prompts are processed is "
        "unknown; use Standard."
    )


@pytest.mark.parametrize("sku", ["Standard", "ProvisionedManaged"])
def test_a_deployment_in_the_accounts_own_geography_is_fine(sku):
    assert model_problem("azurerm_cognitive_deployment.extraction", {"sku": [{"name": sku}]}) is None


# residency_problems: the whole plan.


def test_the_recorded_plan():
    assert residency_problems(load("plan.json"), DECIDED) == [
        "aws_db_instance_automated_backups_replication.intake keeps data in eu-west-1, outside the UK.",
        "aws_dynamodb_table.sessions keeps data in eu-west-1, outside the UK.",
        "aws_cloudfront_distribution.intake_page is a global service with no region; record a decision on whether "
        "it may hold client data.",
        "azurerm_cognitive_deployment.extraction is a GlobalStandard deployment, so prompts may be processed outside "
        "the UK; use Standard.",
    ]


def test_every_uk_region_is_fine_and_any_other_is_named():
    found = residency_problems(
        plan(
            resource("aws_db_instance.a", {"region": "eu-west-2"}),
            resource("azurerm_storage_account.b", {"location": "uksouth", "account_replication_type": "GRS"}),
            resource("azurerm_key_vault.c", {"location": "UK West"}),
            resource("aws_s3_bucket.d", {"region": "us-east-1"}),
            resource("azurerm_storage_account.e", {"location": "westeurope", "account_replication_type": "LRS"}),
        ),
        {},
    )
    assert found == [
        "aws_s3_bucket.d keeps data in us-east-1, outside the UK.",
        "azurerm_storage_account.e keeps data in westeurope, outside the UK.",
    ]


def test_a_backup_copy_in_another_region_is_named_even_when_the_source_is_in_the_uk():
    found = residency_problems(
        plan(resource("aws_db_instance_automated_backups_replication.intake", {"region": "eu-central-1"})), {}
    )
    assert found == ["aws_db_instance_automated_backups_replication.intake keeps data in eu-central-1, outside the UK."]
    table = {"region": "eu-west-2", "replica": [{"region_name": "us-east-1"}]}
    assert residency_problems(plan(resource("aws_dynamodb_table.sessions", table)), {}) == [
        "aws_dynamodb_table.sessions keeps data in us-east-1, outside the UK."
    ]


def test_a_replica_whose_region_is_not_known_until_apply_is_named():
    # The plan leaves an unknown value out of `after` and marks it in `after_unknown`: a copy the check cannot place.
    table = {"region": "eu-west-2", "replica": [{"region_name": "eu-west-2"}, {}, {"region_name": None}]}
    change = resource("aws_dynamodb_table.sessions", table)
    change["change"]["after_unknown"] = {"replica": [{}, {"region_name": True}, {"region_name": True}]}
    assert residency_problems(plan(change), {}) == [
        "aws_dynamodb_table.sessions has a copy whose region is not known until apply; set each replica's region_name."
    ]


def test_only_a_tables_replicas_are_read_as_its_copies():
    # A secret's replica block names its copy by `region`, not `region_name`: it is not a table's replica.
    secret = {"region": "eu-west-2", "replica": [{"region": "eu-west-2"}]}
    assert residency_problems(plan(resource("aws_secretsmanager_secret.model_key", secret)), {}) == []


def test_a_resource_with_no_region_of_its_own_is_named():
    found = residency_problems(plan(resource("aws_db_instance.intake", {"identifier": "acme-law-intake"})), {})
    assert found == ["aws_db_instance.intake has no region of its own; set its region or location."]


def test_a_table_with_replicas_but_no_region_of_its_own_is_named():
    table = {"replica": [{"region_name": "eu-west-2"}]}
    assert residency_problems(plan(resource("aws_dynamodb_table.sessions", table)), {}) == [
        "aws_dynamodb_table.sessions has no region of its own; set its region or location."
    ]


def test_a_global_service_needs_a_recorded_decision():
    role = resource("aws_iam_role.intake_task", {"name": "acme-law-intake-task"})
    assert residency_problems(plan(role), DECIDED) == []
    assert residency_problems(plan(role), {}) == [
        "aws_iam_role.intake_task is a global service with no region; record a decision on whether it may hold "
        "client data."
    ]
    # A decision for one global resource is not a decision for another.
    zone = resource("aws_route53_zone.firm", {"name": "acme-law.example"})
    assert len(residency_problems(plan(role, zone), DECIDED)) == 1


def test_a_model_deployment_is_checked_by_its_sku_not_for_a_region():
    deployment = resource("azurerm_cognitive_deployment.extraction", {"sku": [{"name": "Standard"}]})
    assert residency_problems(plan(deployment), {}) == []


def test_deleted_resources_and_data_sources_are_left_out():
    found = residency_problems(
        plan(
            resource("aws_s3_bucket.pilot_exports", None, actions=("delete",)),
            resource("data.aws_region.current", {"region": "us-east-1"}, actions=("read",), mode="data"),
        ),
        {},
    )
    assert found == []
