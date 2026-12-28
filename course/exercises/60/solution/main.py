"""Step 6.1: what it will cost. A monthly estimate, in pounds, from the plan's resources and a price list, plus the
model's calls from course 2's cost ledger, worked in exact decimals and rounded once, to the penny, at the end.

Everything here reads files beside this one: a recorded plan, an invented price list and an invented week of the
ledger. No cloud, no pricing service and no network. Run it with `python main.py`.
"""

import calendar
import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent

# The setting that picks a resource's price when one type comes in sizes: a database's instance class.
SIZES = {"aws_db_instance": "instance_class"}
# The setting that says how many copies of a resource run at once: the service's tasks.
COUNTS = {"aws_ecs_service": "desired_count"}
# The setting that holds a resource's storage, in GB (gigabytes), priced per GB per month.
STORAGE = {"aws_db_instance": "allocated_storage"}
# One penny: the estimate's total is rounded to it.
PENNY = Decimal("0.01")
# The line of the estimate that holds the model's calls.
MODEL_LINE = "model calls"


class UnknownPrice(Exception):
    """A resource the price list does not name: never priced as zero."""


def load(name: str) -> dict[str, Any]:
    """A file beside this one."""
    data: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return data


def remaining(plan: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """(address, type, settings after the plan) for each managed resource that exists once the plan is applied: one
    it creates, changes or leaves alone, in the plan's order. A resource it deletes, and a data source, cost
    nothing."""
    return [
        (change["address"], change["type"], change["change"]["after"])
        for change in plan.get("resource_changes") or []
        if change.get("mode") == "managed" and change["change"].get("after") is not None
    ]


def hours_in(year: int, month: int) -> int:
    """The hours in one calendar month: its days times 24. A cloud bills the hours a resource runs, and a month has
    672, 696, 720 or 744 of them. (A bill counts in UTC, so the UK's change of clock does not add or take one.)"""
    return calendar.monthrange(year, month)[1] * 24


def resource_cost(type_: str, after: dict[str, Any], prices: dict[str, Any], hours: int) -> Decimal:
    """What one resource costs in a month of `hours`, in exact decimals, never rounded.

    A type in prices["free"] costs Decimal("0"). Otherwise the sum of whichever of these the price list has for it:
    - per_hour: the price for the type, or for "<type> <size>" when the type is in SIZES (its size is that setting),
      times `hours`, times the number running (the setting in COUNTS, 1 when the type is not there);
    - per_gb_month: the price for the type, times its storage (the setting in STORAGE);
    - per_month: the price for the type, once.
    A type with none of the three, or a type in SIZES with no per_hour price for its size, raises
    UnknownPrice("No price for <type or type and size>"): a database of an unknown size is not priced as its storage
    alone."""
    if type_ in prices["free"]:
        return Decimal("0")
    key = f"{type_} {after[SIZES[type_]]}" if type_ in SIZES else type_
    known = [key in prices["per_hour"], type_ in prices["per_gb_month"], type_ in prices["per_month"]]
    if not any(known) or (type_ in SIZES and not known[0]):
        raise UnknownPrice(f"No price for {key}")
    cost = Decimal("0")
    if key in prices["per_hour"]:
        count = int(after[COUNTS[type_]]) if type_ in COUNTS else 1
        cost += Decimal(prices["per_hour"][key]) * hours * count
    if type_ in prices["per_gb_month"]:
        cost += Decimal(prices["per_gb_month"][type_]) * int(after[STORAGE[type_]])
    if type_ in prices["per_month"]:
        cost += Decimal(prices["per_month"][type_])
    return cost


def model_cost(ledger: dict[str, Any], days: int) -> Decimal:
    """The model's calls for a month of `days`: the ledger's costs added up, divided by the number of days it covers
    (from `from` to `to`, both included), times `days`, multiplied before it is divided so that a cost that comes
    out exact stays exact (0.055 is not 0.054999...). Decimals, never rounded."""
    covered = (date.fromisoformat(ledger["to"]) - date.fromisoformat(ledger["from"])).days + 1
    spent = sum((Decimal(entry["cost"]) for entry in ledger["entries"]), Decimal("0"))
    return spent * days / covered


def estimate(
    plan: dict[str, Any], prices: dict[str, Any], ledger: dict[str, Any], year: int, month: int
) -> dict[str, Decimal]:
    """The month's estimate: one line per remaining resource (by address, in the plan's order, free ones included at
    zero), then MODEL_LINE, each in exact decimals; then "total", their sum rounded once to the penny, half up
    (ROUND_HALF_UP: 0.005 goes up to 0.01). Any resource with no price raises UnknownPrice."""
    hours = hours_in(year, month)
    lines = {address: resource_cost(type_, after, prices, hours) for address, type_, after in remaining(plan)}
    lines[MODEL_LINE] = model_cost(ledger, calendar.monthrange(year, month)[1])
    lines["total"] = sum(lines.values(), Decimal("0")).quantize(PENNY, rounding=ROUND_HALF_UP)
    return lines


def demo() -> None:
    """The firm's first two months on the plan: February 2027 has 672 hours, March 744."""
    plan, prices, ledger = load("plan.json"), load("prices.json"), load("ledger.json")
    for year, month in ((2027, 2), (2027, 3)):
        lines = estimate(plan, prices, ledger, year, month)
        print(f"{calendar.month_name[month]} {year}, {hours_in(year, month)} hours:")
        for name, cost in lines.items():
            if name != "total":
                print(f"  {name}: £{cost.quantize(PENNY, rounding=ROUND_HALF_UP)}")
        print(f"  Total: £{lines['total']}")


if __name__ == "__main__":
    demo()
