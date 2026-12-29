"""Tests for step 7.6. Recorded plans and plans written here, read as data: no Terraform, no cloud and no network."""

import copy

import pytest

from main import ALLOW, boundary_problems, load, residency_problems, unknown

DECISIONS = load("decisions.json")["decisions"]
DEPLOYMENT = "azurerm_cognitive_deployment.extraction"


def resource(address, after, actions=("create",)):
    type_ = address.split(".")[-2]
    return {"address": address, "mode": "managed", "type": type_, "change": {"actions": list(actions), "after": after}}


def plan(*resources):
    return {"resource_changes": list(resources)}


def firewall(*hosts, kind="ALLOWLIST"):
    source = {"generated_rules_type": kind, "target_types": ["TLS_SNI"], "targets": list(hosts)}
    return resource(
        "aws_networkfirewall_rule_group.egress", {"rule_group": [{"rules_source": [{"rules_source_list": [source]}]}]}
    )


def lifecycle(days=30, status="Enabled"):
    rule = {"id": "declined", "status": status, "filter": [{"prefix": "declined/"}], "expiration": [{"days": days}]}
    return resource("aws_s3_bucket_lifecycle_configuration.documents", {"rule": [rule]})


def deployment(kind="Standard"):
    return resource(DEPLOYMENT, {"sku": [{"name": kind, "capacity": 10}]})


# residency_problems: the UK, the model included.


def test_the_intake_plan_is_in_the_uk():
    assert residency_problems(load("plan.json"), DECISIONS) == []


def test_the_pilots_model_is_outside_the_uk_twice_over():
    assert residency_problems(load("plan-pilot.json"), DECISIONS) == [
        "azurerm_cognitive_account.intake is in swedencentral, outside the UK.",
        "azurerm_cognitive_deployment.extraction is a GlobalStandard deployment, which can process prompts outside the "
        "UK.",
    ]


@pytest.mark.parametrize("kind", ["GlobalStandard", "DataZoneStandard", "DeveloperTier", None])
def test_only_a_type_that_processes_in_the_geography_passes(kind):
    found = residency_problems(plan(deployment(kind)), DECISIONS)
    assert found == [f"{DEPLOYMENT} is a {kind} deployment, which can process prompts outside the UK."]
    assert residency_problems(plan(deployment("ProvisionedManaged")), DECISIONS) == []


def test_a_model_deployment_needs_a_recorded_check_of_its_model():
    assert residency_problems(plan(deployment()), {}) == [
        f"{DEPLOYMENT} has no recorded check that its model is offered as a Standard deployment in UK South."
    ]


def test_every_other_resource_is_in_a_uk_region_or_named():
    found = residency_problems(
        plan(
            resource("aws_s3_bucket.a", {"region": "eu-west-1"}),
            resource("azurerm_storage_account.b", {"location": "UK South"}),
            resource("aws_db_instance.c", {}),
        ),
        {},
    )
    assert found == [
        "aws_s3_bucket.a is in eu-west-1, outside the UK.",
        "aws_db_instance.c has no region; set its region or location.",
    ]


# boundary_problems: private, three hosts, 30 days.


def test_the_intake_plan_is_private_and_limited():
    assert boundary_problems(load("plan.json")) == []


def test_a_public_database_and_an_open_model_account_are_named():
    found = boundary_problems(
        plan(
            resource("aws_db_instance.intake", {"publicly_accessible": True}),
            resource("azurerm_cognitive_account.intake", {}),
            resource("azurerm_cognitive_account.other", {"public_network_access_enabled": True}),
            resource("azurerm_cognitive_account.closed", {"public_network_access_enabled": False}),
        )
    )
    assert found == [
        "aws_db_instance.intake has a public address.",
        "azurerm_cognitive_account.intake can be reached from the internet; set public_network_access_enabled to "
        "false.",
        "azurerm_cognitive_account.other can be reached from the internet; set public_network_access_enabled to false.",
    ]


def test_the_allow_list_is_exactly_the_three_hosts_in_any_order():
    assert boundary_problems(plan(firewall(*reversed(ALLOW)))) == []
    assert boundary_problems(plan(firewall(*ALLOW, ".openai.azure.com", "example.com"))) == [
        "aws_networkfirewall_rule_group.egress allows .openai.azure.com, example.com as well as the service's three "
        "hosts."
    ]
    assert boundary_problems(plan(firewall(ALLOW[0]))) == [
        f"aws_networkfirewall_rule_group.egress does not allow {ALLOW[1]}, {ALLOW[2]}."
    ]


def test_a_deny_list_allows_none_of_the_hosts():
    assert boundary_problems(plan(firewall(*ALLOW, kind="DENYLIST"))) == [
        f"aws_networkfirewall_rule_group.egress does not allow {', '.join(ALLOW)}."
    ]


@pytest.mark.parametrize(("days", "status"), [(365, "Enabled"), (29, "Enabled"), (30, "Disabled")])
def test_documents_are_deleted_after_30_days_by_an_enabled_rule(days, status):
    assert boundary_problems(plan(lifecycle(days, status))) == [
        "aws_s3_bucket_lifecycle_configuration.documents does not delete documents after 30 days."
    ]
    assert boundary_problems(plan(lifecycle())) == []


def test_a_deleted_resource_is_not_checked():
    gone = resource("aws_db_instance.old", None, actions=("delete",))
    assert boundary_problems(plan(gone)) == [] and residency_problems(plan(gone), {}) == []


# The database must say it is private, and the 30-day rule must cover the declined documents.

PLAN = load("plan.json")


def changed(kind, change):
    plan = copy.deepcopy(PLAN)
    for item in plan["resource_changes"]:
        if item["type"] == kind:
            change(item)
    return boundary_problems(plan)


def test_a_database_whose_public_access_is_known_only_after_apply_is_reported():
    def unknown(item):
        del item["change"]["after"]["publicly_accessible"]
        item["change"]["after_unknown"] = {"publicly_accessible": True}

    assert changed("aws_db_instance", unknown) == [
        "aws_db_instance.intake may have a public address: publicly_accessible is known only after apply; set it to "
        "false."
    ]


@pytest.mark.parametrize("value", ["missing", None, "false"])
def test_a_database_that_does_not_say_false_is_reported(value):
    def unsaid(item):
        if value == "missing":
            del item["change"]["after"]["publicly_accessible"]
        else:
            item["change"]["after"]["publicly_accessible"] = value

    assert changed("aws_db_instance", unsaid) == [
        "aws_db_instance.intake does not say it is private; set publicly_accessible to false."
    ]


def first_rule(item):
    return item["change"]["after"]["rule"][0]


LIFECYCLE = "aws_s3_bucket_lifecycle_configuration"
NOT_DELETED = ["aws_s3_bucket_lifecycle_configuration.documents does not delete documents after 30 days."]


def test_a_30_day_rule_for_other_documents_does_not_delete_the_declined_ones():
    assert changed(LIFECYCLE, lambda item: first_rule(item).update(filter=[{"prefix": "unrelated/"}])) == NOT_DELETED


def test_a_30_day_rule_for_other_documents_beside_a_disabled_one_for_the_declined_does_not_count():
    def swap(item):
        other = {**copy.deepcopy(first_rule(item)), "id": "other", "filter": [{"prefix": "unrelated/"}]}
        first_rule(item)["status"] = "Disabled"
        item["change"]["after"]["rule"].append(other)

    assert changed(LIFECYCLE, swap) == NOT_DELETED


@pytest.mark.parametrize("filter_", [[], [{}], [{"prefix": ""}], [{"prefix": "declined"}], [{"prefix": None}]])
def test_a_30_day_rule_for_the_whole_bucket_or_a_wider_prefix_would_delete_accepted_matters_too(filter_):
    assert changed(LIFECYCLE, lambda item: first_rule(item).update(filter=filter_)) == NOT_DELETED


def test_a_30_day_rule_inside_the_declined_folder_counts():
    assert changed(LIFECYCLE, lambda item: first_rule(item).update(filter=[{"prefix": "declined/2027/"}])) == []


def test_a_30_day_rule_filtered_by_tag_does_not_cover_every_declined_document():
    tagged = [{"prefix": "declined/", "tag": [{"key": "kind", "value": "letter"}]}]
    assert changed(LIFECYCLE, lambda item: first_rule(item).update(filter=tagged)) == NOT_DELETED


def test_a_prefix_filter_in_the_shape_terraform_writes_covers_the_declined_documents():
    # terraform show -json writes every setting of a filter block, the empty ones too.
    written = [
        {"prefix": "declined/", "tag": [], "and": [], "object_size_greater_than": None, "object_size_less_than": None}
    ]
    assert changed(LIFECYCLE, lambda item: first_rule(item).update(filter=written)) == []


@pytest.mark.parametrize(("prefix", "found"), [("declined/", []), ("unrelated/", NOT_DELETED)])
def test_a_rules_own_older_prefix_is_read_too(prefix, found):
    def older(item):
        first_rule(item).pop("filter", None)
        first_rule(item)["prefix"] = prefix

    assert changed(LIFECYCLE, older) == found


@pytest.mark.parametrize(("older", "filtered"), [("declined/", "unrelated/"), ("unrelated/", "declined/")])
def test_a_rule_whose_older_prefix_and_filter_prefix_disagree_does_not_count(older, filtered):
    # A rule with both prefixes, one of them outside declined/: the check cannot tell which one applies, so the rule
    # might delete documents outside declined/, and it does not count. Terraform's provider does not write this
    # shape, but a plan file edited by hand could hold it.
    def both(item):
        first_rule(item)["prefix"] = older
        first_rule(item)["filter"] = [{"prefix": filtered}]

    assert changed(LIFECYCLE, both) == NOT_DELETED


def test_unknown_reads_the_settings_of_the_resource_named():
    found = {
        "resource_changes": [
            {"address": "aws_db_instance.other", "change": {"after_unknown": {"publicly_accessible": True}}},
            {"address": "aws_db_instance.intake", "change": {"after_unknown": {"endpoint": True}}},
        ]
    }
    assert unknown(found, "aws_db_instance.intake") == {"endpoint": True}
    assert unknown(found, "aws_db_instance.missing") == {}
