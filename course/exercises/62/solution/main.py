"""Step 6.2: budgets and alerts as code. The firm's AWS budget and its Azure budget are written in Terraform; this step
reads them from the plan and refuses one that would warn too late, or warn nobody at the firm.

Everything here reads recorded plans beside this one: the JSON that `terraform show -json` prints. No Terraform, no
cloud and no network. Run it with `python main.py`.
"""

import json
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Literal

HERE = Path(__file__).parent

# The budget resource for each cloud, and the start of every resource type in that cloud.
BUDGETS = {"aws": "aws_budgets_budget", "azure": "azurerm_consumption_budget_resource_group"}
PREFIXES = {"aws": "aws_", "azure": "azurerm_"}
# The comparison operators that fire when spend goes above the line, in each cloud's spelling.
RISING = frozenset({"GREATER_THAN", "GreaterThan", "GreaterThanOrEqualTo"})
# The people at the firm who own its bill: an alert must reach at least one of them by email.
OWNERS = {
    "priya.shah@acme-law.example": "Priya Shah, the firm's IT manager",
    "tom.reid@acme-law.example": "Tom Reid, the firm's practice manager",
}

Kind = Literal["actual", "forecast"]


@dataclass(frozen=True)
class Alert:
    """One budget alert, the same for both clouds: what it watches, at what percentage of the budget, and the email
    addresses it goes to. Given."""

    kind: Kind
    percent: Decimal
    emails: tuple[str, ...]


def load(name: str) -> dict[str, Any]:
    """A recorded plan beside this one."""
    plan: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return plan


def in_plan(plan: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """(address, type, settings after the plan) for each managed resource the plan leaves in place, in its order."""
    return [
        (change["address"], change["type"], change["change"]["after"])
        for change in plan.get("resource_changes") or []
        if change.get("mode") == "managed" and change["change"].get("after") is not None
    ]


def alerts(type_: str, after: dict[str, Any]) -> list[Alert]:
    """The alerts of one budget that fire when spend goes above their line (an operator in RISING), in the order of
    its `notification` blocks. Any other alert, and an Azure alert with `enabled` false, is left out.

    - aws_budgets_budget: `notification_type` "ACTUAL" is actual and "FORECASTED" is forecast; with `threshold_type`
      "PERCENTAGE" the percent is `threshold`, and with "ABSOLUTE_VALUE" it is `threshold` as a percentage of
      `limit_amount` (times 100 before it is divided, to Decimal's 28 significant digits); the emails are
      `subscriber_email_addresses`.
    - azurerm_consumption_budget_resource_group: `threshold_type` "Forecasted" is forecast, and "Actual", or none
      (the provider's default), is actual; `threshold` is always a percentage; `enabled` is true unless it is
      false; the emails are `contact_emails`.
    Every percent is a Decimal made from the value's text, and the emails are a tuple in the order written."""
    found = []
    for note in after.get("notification") or []:
        operator = note.get("comparison_operator") if type_ == BUDGETS["aws"] else note.get("operator")
        if operator not in RISING:
            continue
        if type_ == BUDGETS["aws"]:
            kind: Kind = "forecast" if note.get("notification_type") == "FORECASTED" else "actual"
            percent = Decimal(str(note["threshold"]))
            if note.get("threshold_type") == "ABSOLUTE_VALUE":
                percent = percent * 100 / Decimal(str(after["limit_amount"]))
            emails = note.get("subscriber_email_addresses") or []
        else:
            if note.get("enabled") is False:
                continue
            kind = "forecast" if note.get("threshold_type") == "Forecasted" else "actual"
            percent = Decimal(str(note["threshold"]))
            emails = note.get("contact_emails") or []
        found.append(Alert(kind, percent, tuple(emails)))
    return found


def alert_problems(address: str, found: list[Alert]) -> list[str]:
    """What is wrong with one budget's alerts (from `alerts`), in this order:
    - no actual alert: "<address> has no alert on actual spend."
    - no forecast alert: "<address> has no alert on forecast spend, so it warns only after the money is spent."
    - then, for each alert in order that reaches nobody in OWNERS: "<address>'s <kind> alert at <percent>% reaches
      nobody at the firm; send it to Priya Shah or Tom Reid.", with <percent> rounded to 2 decimal places, half
      up, and written with no trailing zeros (80, not 80.00; 62.5 stays 62.5; 400 of a 520 limit is 76.92)."""
    problems = []
    if not any(alert.kind == "actual" for alert in found):
        problems.append(f"{address} has no alert on actual spend.")
    if not any(alert.kind == "forecast" for alert in found):
        problems.append(f"{address} has no alert on forecast spend, so it warns only after the money is spent.")
    for alert in found:
        if not any(email in OWNERS for email in alert.emails):
            percent = format(alert.percent.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP).normalize(), "f")
            problems.append(
                f"{address}'s {alert.kind} alert at {percent}% reaches nobody at the firm; send it to Priya Shah or "
                "Tom Reid."
            )
    return problems


def budget_problems(plan: dict[str, Any]) -> list[str]:
    """Why the plan's budgets cannot be handed over. Empty means they can.

    First, for each cloud in BUDGETS, in that order, that the plan has a resource in (a type that starts with its
    PREFIXES entry) and no budget for: "The plan has <cloud> resources and no <cloud> budget (<budget type>).",
    with <cloud> as "AWS" or "Azure". Then, for each budget in the plan's order: an AWS budget whose
    `budget_type` is not "COST" ("<address> watches usage, not cost; set budget_type to COST."), then its
    alert_problems."""
    remaining = in_plan(plan)
    problems = []
    for cloud, budget in BUDGETS.items():
        has_resources = any(type_.startswith(PREFIXES[cloud]) for _, type_, _ in remaining)
        if has_resources and not any(type_ == budget for _, type_, _ in remaining):
            name = "AWS" if cloud == "aws" else "Azure"
            problems.append(f"The plan has {name} resources and no {name} budget ({budget}).")
    for address, type_, after in remaining:
        if type_ not in BUDGETS.values():
            continue
        if type_ == BUDGETS["aws"] and after.get("budget_type") != "COST":
            problems.append(f"{address} watches usage, not cost; set budget_type to COST.")
        problems += alert_problems(address, alerts(type_, after))
    return problems


def demo() -> None:
    """The firm's budgets, and the pilot's one budget."""
    for name in ("plan.json", "plan-pilot.json"):
        print(f"{name}:")
        for line in budget_problems(load(name)) or ["Every budget warns early, and warns someone at the firm."]:
            print(" ", line)


if __name__ == "__main__":
    demo()
