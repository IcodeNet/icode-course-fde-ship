"""Tests for step 6.2. Recorded plans and plans written here, read as data: no Terraform, no cloud and no network."""

from decimal import Decimal

from main import Alert, alert_problems, alerts, budget_problems, load

IT = "priya.shah@acme-law.example"
ENGINEER = "sam.okafor@northgate-ai.example"


def resource(address, after, actions=("create",)):
    type_ = address.split(".")[-2]
    return {"address": address, "mode": "managed", "type": type_, "change": {"actions": list(actions), "after": after}}


def plan(*resources):
    return {"resource_changes": list(resources)}


def aws(*notes, budget_type="COST", limit="500"):
    return {"budget_type": budget_type, "limit_amount": limit, "notification": list(notes)}


def aws_note(kind="ACTUAL", threshold=80, emails=(IT,), ttype="PERCENTAGE", op="GREATER_THAN"):
    return {
        "comparison_operator": op,
        "notification_type": kind,
        "threshold": threshold,
        "threshold_type": ttype,
        "subscriber_email_addresses": list(emails),
    }


def azure_note(threshold=80, emails=(IT,), op="GreaterThan", **extra):
    return {"operator": op, "threshold": threshold, "contact_emails": list(emails), **extra}


GOOD_AWS = aws(aws_note(), aws_note("FORECASTED", 100))
GOOD_AZURE = {
    "amount": 60,
    "notification": [azure_note(threshold_type="Actual"), azure_note(100, threshold_type="Forecasted")],
}


# alerts: both clouds read the same way.


def test_an_aws_budgets_alerts():
    assert alerts("aws_budgets_budget", GOOD_AWS) == [
        Alert("actual", Decimal("80"), (IT,)),
        Alert("forecast", Decimal("100"), (IT,)),
    ]


def test_an_azure_budgets_alerts():
    assert alerts("azurerm_consumption_budget_resource_group", GOOD_AZURE) == [
        Alert("actual", Decimal("80"), (IT,)),
        Alert("forecast", Decimal("100"), (IT,)),
    ]


def test_an_azure_alert_with_no_threshold_type_is_on_actual_spend():
    found = alerts("azurerm_consumption_budget_resource_group", {"notification": [azure_note(90)]})
    assert found == [Alert("actual", Decimal("90"), (IT,))]


def test_a_disabled_azure_alert_is_left_out():
    budget = {"notification": [azure_note(100, threshold_type="Forecasted", enabled=False), azure_note(enabled=True)]}
    assert alerts("azurerm_consumption_budget_resource_group", budget) == [Alert("actual", Decimal("80"), (IT,))]


def test_an_absolute_threshold_is_read_as_a_percentage_of_the_limit():
    found = alerts("aws_budgets_budget", aws(aws_note(threshold=400, ttype="ABSOLUTE_VALUE"), limit="500"))
    assert found == [Alert("actual", Decimal("80"), (IT,))]
    found = alerts("aws_budgets_budget", aws(aws_note(threshold=325, ttype="ABSOLUTE_VALUE"), limit="520"))
    assert found[0].percent == Decimal("62.5")


def test_only_alerts_on_spend_going_up_count():
    budget = aws(aws_note(op="LESS_THAN"), aws_note(op="EQUAL_TO"), aws_note("FORECASTED", 100))
    assert alerts("aws_budgets_budget", budget) == [Alert("forecast", Decimal("100"), (IT,))]
    azure = {"notification": [azure_note(op="EqualTo"), azure_note(100, op="GreaterThanOrEqualTo")]}
    assert alerts("azurerm_consumption_budget_resource_group", azure) == [Alert("actual", Decimal("100"), (IT,))]


def test_the_emails_are_kept_in_order():
    found = alerts("aws_budgets_budget", aws(aws_note(emails=(ENGINEER, IT))))
    assert found[0].emails == (ENGINEER, IT)


# alert_problems: early enough, and to someone at the firm.


def test_an_actual_and_a_forecast_alert_to_the_firm_pass():
    assert alert_problems("aws_budgets_budget.intake", alerts("aws_budgets_budget", GOOD_AWS)) == []


def test_actual_spend_only_warns_too_late():
    found = alerts("aws_budgets_budget", aws(aws_note(), aws_note(threshold=100)))
    assert alert_problems("aws_budgets_budget.intake", found) == [
        "aws_budgets_budget.intake has no alert on forecast spend, so it warns only after the money is spent."
    ]


def test_forecast_only_is_named_too():
    assert alert_problems("b", [Alert("forecast", Decimal("100"), (IT,))]) == ["b has no alert on actual spend."]


def test_no_alerts_at_all():
    assert alert_problems("b", []) == [
        "b has no alert on actual spend.",
        "b has no alert on forecast spend, so it warns only after the money is spent.",
    ]


def test_an_alert_that_reaches_nobody_at_the_firm_is_named_with_its_percent():
    found = [
        Alert("actual", Decimal("80.00"), (ENGINEER,)),
        Alert("forecast", Decimal("62.5"), ()),
        Alert("actual", Decimal("100"), (ENGINEER, "tom.reid@acme-law.example")),
    ]
    assert alert_problems("b", found) == [
        "b's actual alert at 80% reaches nobody at the firm; send it to Priya Shah or Tom Reid.",
        "b's forecast alert at 62.5% reaches nobody at the firm; send it to Priya Shah or Tom Reid.",
    ]


def test_a_percentage_from_an_amount_is_shown_rounded():
    found = alerts("aws_budgets_budget", aws(aws_note(threshold=400, ttype="ABSOLUTE_VALUE", emails=()), limit="520"))
    assert alert_problems("b", found) == [
        "b has no alert on forecast spend, so it warns only after the money is spent.",
        "b's actual alert at 76.92% reaches nobody at the firm; send it to Priya Shah or Tom Reid.",
    ]
    half = [Alert("actual", Decimal("12.345"), ()), Alert("forecast", Decimal("100"), (IT,))]
    assert (
        alert_problems("b", half)[0]
        == "b's actual alert at 12.35% reaches nobody at the firm; send it to Priya Shah or Tom Reid."
    )


def test_an_address_that_only_ends_like_the_firms_is_not_the_firm():
    found = [Alert("actual", Decimal("80"), ("priya.shah@acme-law.example.attacker.example",))]
    found += [Alert("forecast", Decimal("100"), ("PRIYA.SHAH@ACME-LAW.EXAMPLE.co",))]
    assert len(alert_problems("b", found)) == 2


# budget_problems: the whole plan.


def test_the_firms_budgets_pass():
    assert budget_problems(load("plan.json")) == []


def test_the_pilots_budget_is_refused():
    assert budget_problems(load("plan-pilot.json")) == [
        "The plan has Azure resources and no Azure budget (azurerm_consumption_budget_resource_group).",
        "aws_budgets_budget.pilot has no alert on forecast spend, so it warns only after the money is spent.",
        "aws_budgets_budget.pilot's actual alert at 100% reaches nobody at the firm; send it to Priya Shah or Tom "
        "Reid.",
    ]


def test_each_cloud_with_resources_needs_its_own_budget():
    found = budget_problems(plan(resource("aws_lb.intake", {}), resource("azurerm_cognitive_account.intake", {})))
    assert found == [
        "The plan has AWS resources and no AWS budget (aws_budgets_budget).",
        "The plan has Azure resources and no Azure budget (azurerm_consumption_budget_resource_group).",
    ]
    assert budget_problems(plan(resource("aws_lb.intake", {}), resource("aws_budgets_budget.b", GOOD_AWS))) == []


def test_a_deleted_budget_is_no_budget():
    gone = resource("aws_budgets_budget.b", None, actions=("delete",))
    assert budget_problems(plan(resource("aws_lb.intake", {}), gone)) == [
        "The plan has AWS resources and no AWS budget (aws_budgets_budget)."
    ]


def test_a_usage_budget_watches_hours_not_money():
    found = budget_problems(plan(resource("aws_budgets_budget.b", {**GOOD_AWS, "budget_type": "USAGE"})))
    assert found == ["aws_budgets_budget.b watches usage, not cost; set budget_type to COST."]


def test_each_budgets_alerts_are_checked_in_the_plans_order():
    found = budget_problems(
        plan(
            resource("azurerm_consumption_budget_resource_group.model", {"notification": [azure_note()]}),
            resource("aws_budgets_budget.b", aws(aws_note("FORECASTED", 100))),
        )
    )
    assert found == [
        "azurerm_consumption_budget_resource_group.model has no alert on forecast spend, so it warns only after the "
        "money is spent.",
        "aws_budgets_budget.b has no alert on actual spend.",
    ]
