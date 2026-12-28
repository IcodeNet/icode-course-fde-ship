"""Tests for step 6.1. A recorded plan, an invented price list and ledger, and plans written here: no cloud and no
network."""

from decimal import Decimal

import pytest

from main import MODEL_LINE, UnknownPrice, estimate, hours_in, load, model_cost, resource_cost

PRICES = load("prices.json")
LEDGER = load("ledger.json")


def resource(address, after, actions=("create",), mode="managed"):
    type_ = address.split(".")[-2]
    return {"address": address, "mode": mode, "type": type_, "change": {"actions": list(actions), "after": after}}


def plan(*resources):
    return {"resource_changes": list(resources)}


def ledger(*costs, start="2027-01-01"):
    day = int(start[-2:])
    end = f"{start[:-2]}{day + len(costs) - 1:02d}"
    return {"from": start, "to": end, "entries": [{"cost": cost} for cost in costs]}


# hours_in: the hours in a calendar month.


@pytest.mark.parametrize(("year", "month", "hours"), [(2027, 2, 672), (2028, 2, 696), (2027, 4, 720), (2027, 3, 744)])
def test_a_month_has_its_own_days_of_hours(year, month, hours):
    assert hours_in(year, month) == hours


# resource_cost: one resource for one month, exact.


def test_a_database_is_priced_by_its_size_and_its_storage():
    after = {"instance_class": "db.t4g.medium", "allocated_storage": 50}
    assert resource_cost("aws_db_instance", after, PRICES, 672) == Decimal("0.0712") * 672 + Decimal("0.1270") * 50
    bigger = {"instance_class": "db.t4g.large", "allocated_storage": 50}
    assert resource_cost("aws_db_instance", bigger, PRICES, 672) == Decimal("95.6928") + Decimal("6.35")


def test_the_cost_is_an_exact_decimal_not_a_float():
    cost = resource_cost("aws_lb", {}, PRICES, 744)
    assert isinstance(cost, Decimal) and cost == Decimal("16.7400")


def test_every_copy_that_runs_is_priced():
    assert resource_cost("aws_ecs_service", {"desired_count": 2}, PRICES, 672) == Decimal("55.1040")
    assert resource_cost("aws_ecs_service", {"desired_count": 3}, PRICES, 672) == Decimal("82.6560")


def test_a_monthly_price_is_charged_once_whatever_the_hours():
    assert resource_cost("aws_kms_key", {}, PRICES, 672) == resource_cost("aws_kms_key", {}, PRICES, 744)
    assert resource_cost("aws_kms_key", {}, PRICES, 744) == Decimal("0.80")


def test_a_free_type_costs_nothing():
    assert resource_cost("aws_subnet", {"cidr_block": "10.20.1.0/24"}, PRICES, 744) == Decimal("0")


@pytest.mark.parametrize(
    ("type_", "after", "named"),
    [
        ("aws_instance", {"instance_type": "t3.large"}, "aws_instance"),
        ("aws_db_instance", {"instance_class": "db.r7g.xlarge", "allocated_storage": 0}, "db.r7g.xlarge"),
    ],
)
def test_a_resource_with_no_price_is_refused_never_zero(type_, after, named):
    with pytest.raises(UnknownPrice, match=named):
        resource_cost(type_, after, PRICES, 720)


# model_cost: the ledger's days scaled to the month's.


def test_the_recorded_week_scaled_to_a_month():
    # 10.62 pounds over the 7 days from 18 to 24 January, both included.
    assert model_cost(LEDGER, 28) == Decimal("42.48")
    assert model_cost(LEDGER, 31) == Decimal("10.62") / 7 * 31


def test_a_cost_that_comes_out_exact_stays_exact():
    # 0.01375 over 7 days, for 28 days, is exactly 0.055: divided first it is 0.05499..., which rounds to 0.05.
    week = ledger("0.01375", start="2027-01-01")
    week["to"] = "2027-01-07"
    assert model_cost(week, 28) == Decimal("0.055")
    assert estimate(plan(), PRICES, week, 2027, 2)["total"] == Decimal("0.06")


def test_a_ledger_counts_its_first_and_last_day():
    assert model_cost(ledger("1.00", "2.00"), 30) == Decimal("45")
    assert model_cost(ledger("3.00"), 31) == Decimal("93")


# estimate: one line per resource, the model, and a total rounded once.


def test_the_firms_estimate_for_february_2027():
    lines = estimate(load("plan.json"), PRICES, LEDGER, 2027, 2)
    assert list(lines) == [
        "aws_db_instance.intake",
        "aws_ecs_service.intake",
        "aws_lb.intake",
        "aws_nat_gateway.private_a",
        "aws_networkfirewall_firewall.egress",
        "aws_kms_key.firm",
        "aws_secretsmanager_secret.model_key",
        "aws_subnet.private_a",
        "aws_vpc_security_group_ingress_rule.offices_https",
        MODEL_LINE,
        "total",
    ]
    assert lines["aws_networkfirewall_firewall.egress"] == Decimal("265.4400")
    assert lines["total"] == Decimal("465.72")


def test_the_same_plan_costs_more_in_a_longer_month():
    assert estimate(load("plan.json"), PRICES, LEDGER, 2027, 3)["total"] == Decimal("514.81")


def test_a_deleted_resource_and_a_data_source_cost_nothing():
    lines = estimate(
        plan(
            resource("aws_lb.old", None, actions=("delete",)),
            resource("data.aws_lb.shared", {}, actions=("read",), mode="data"),
            resource("aws_lb.intake", {}),
        ),
        PRICES,
        ledger("0"),
        2027,
        4,
    )
    assert list(lines) == ["aws_lb.intake", MODEL_LINE, "total"]


def test_the_total_is_rounded_once_at_the_end_half_up():
    # Three lines of 0.004 each: rounded one by one they make 0.00, added first they make 0.012, which is 0.01.
    small = {**PRICES, "per_month": {"aws_kms_key": "0.004"}}
    keys = [resource(f"aws_kms_key.k{n}", {}) for n in range(3)]
    assert estimate(plan(*keys), small, ledger("0"), 2027, 4)["total"] == Decimal("0.01")
    # 0.005 goes up to 0.01, not to the even 0.00.
    half = {**PRICES, "per_month": {"aws_kms_key": "0.005"}}
    assert estimate(plan(keys[0]), half, ledger("0"), 2027, 4)["total"] == Decimal("0.01")


def test_the_lines_are_kept_exact_and_only_the_total_is_rounded():
    lines = estimate(plan(resource("aws_lb.intake", {})), PRICES, ledger("0.10"), 2027, 3)
    assert lines["aws_lb.intake"] == Decimal("16.7400") and lines[MODEL_LINE] == Decimal("3.10")
    assert lines["total"] == Decimal("19.84") and lines["total"].as_tuple().exponent == -2


def test_a_plan_with_a_resource_that_has_no_price_is_refused():
    with pytest.raises(UnknownPrice, match="aws_instance"):
        estimate(plan(resource("aws_instance.extra", {"instance_type": "t3.large"})), PRICES, LEDGER, 2027, 2)
