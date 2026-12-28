"""Step 6.3: alert rules you have tested. Recorded months of daily costs, played day by day through the firm's budget
alerts and a spike rule: each month with the alerts it must raise, and the days they must fire on.

Everything here reads one file beside this one: invented months of daily costs, with the alerts the firm expects.
No cloud, no billing data and no network. Run it with `python main.py`.
"""

import calendar
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

HERE = Path(__file__).parent

Kind = Literal["actual", "forecast", "spike"]


@dataclass(frozen=True)
class Rule:
    """One alert rule. `actual` and `forecast` fire above `percent` of the budget, as step 6.2's alerts do. `spike`
    fires on a day that costs more than `factor` times the average of the `window` days before it. Given."""

    name: str
    kind: Kind
    percent: Decimal = Decimal("0")
    factor: Decimal = Decimal("0")
    window: int = 0


@dataclass(frozen=True)
class Fired:
    """One alert: the day it fires and the rule's name. Given."""

    day: date
    rule: str


# The firm's rules: step 6.2's three alerts on its AWS budget, and a spike rule for one expensive day, which a monthly
# budget can take a week to notice.
RULES = (
    Rule("actual 80%", "actual", percent=Decimal("80")),
    Rule("actual 100%", "actual", percent=Decimal("100")),
    Rule("forecast 100%", "forecast", percent=Decimal("100")),
    Rule("spike", "spike", factor=Decimal("3"), window=7),
)


def load(name: str = "months.json") -> dict[str, Any]:
    """The recorded months beside this one, with every cost as a Decimal from its text."""
    data: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    for month in data["months"]:
        month["before"] = [Decimal(cost) for cost in month["before"]]
        month["days"] = [Decimal(cost) for cost in month["days"]]
    data["budget"] = Decimal(data["budget"])
    return data


def forecast(so_far: list[Decimal], days_in_month: int) -> Decimal:
    """What the month is on course to cost: the average of the days so far, times the days in the month. A straight
    line, multiplied before it is divided so that a forecast on the line is exactly on it; Decimal("0") when there are
    no days yet. A division that does not come out exact is rounded to Decimal's 28 significant digits (its default
    precision), far below a penny for any bill here."""
    if not so_far:
        return Decimal("0")
    return sum(so_far, Decimal("0")) * days_in_month / len(so_far)


def is_spike(cost: Decimal, previous: list[Decimal], factor: Decimal) -> bool:
    """True when one day's cost is more than `factor` times the average of `previous`, the days before it (the day
    itself not among them), compared without dividing (cost times the number of days against factor times their
    sum), so an average such as 0.01 / 3 is not rounded first. False when there are no previous days."""
    if not previous:
        return False
    return cost * len(previous) > factor * sum(previous, Decimal("0"))


def play(month: dict[str, Any], budget: Decimal, rules: tuple[Rule, ...] = RULES) -> list[Fired]:
    """The alerts one recorded month raises, played a day at a time, in day order and, on one day, in the order of
    `rules`. `month` has "month" ("2027-04"), "before" (the costs of the days before it, oldest first) and "days"
    (one cost per day of the month, from the 1st).

    On each day, with the month to date being the costs from the 1st up to and including that day:
    - an actual rule fires on the first day the month to date is more than `percent` of the budget, and only then:
      once a month;
    - a forecast rule fires on a day the forecast (from the days so far, including that day) is more than `percent`
      of the budget and the day before's was not (or there is no day before), so it fires again only after the
      forecast has dipped back to or below its line;
    - a spike rule fires on each day that is_spike says is a spike, against the `window` days before it, taken from
      "before" as well when the month has not had that many yet, or all the days there are when there are fewer."""
    year, number = (int(part) for part in month["month"].split("-"))
    length = calendar.monthrange(year, number)[1]
    history = list(month["before"])
    fired: list[Fired] = []
    sent: set[str] = set()
    above: dict[str, bool] = {}
    for index, cost in enumerate(month["days"]):
        day = date(year, number, index + 1)
        so_far = month["days"][: index + 1]
        spent = sum(so_far, Decimal("0"))
        for rule in rules:
            line = budget * rule.percent / 100
            if rule.kind == "actual":
                if spent > line and rule.name not in sent:
                    sent.add(rule.name)
                    fired.append(Fired(day, rule.name))
            elif rule.kind == "forecast":
                now = forecast(so_far, length) > line
                if now and not above.get(rule.name, False):
                    fired.append(Fired(day, rule.name))
                above[rule.name] = now
            elif is_spike(cost, history[max(0, len(history) - rule.window) :], rule.factor):
                fired.append(Fired(day, rule.name))
        history.append(cost)
    return fired


def scenario_problems(data: dict[str, Any], rules: tuple[Rule, ...] = RULES) -> list[str]:
    """Where the rules and the firm's expectations disagree, month by month in the file's order. For each month,
    play it against data["budget"] and compare with its "expected" list ({"day": "2027-04-09", "rule": "spike"}):
    - first each expected alert that did not fire, in the expected order: "<name>: <rule> should fire on <day> and
      does not.";
    - then each alert that fired and was not expected, in the order it fired: "<name>: <rule> fires on <day>, which
      nobody expects."
    where <name> is the month's "name" and <day> is the ISO date. Empty means every rule does what it should."""
    problems = []
    for month in data["months"]:
        fired = play(month, data["budget"], rules)
        expected = [Fired(date.fromisoformat(item["day"]), item["rule"]) for item in month["expected"]]
        problems += [
            f"{month['name']}: {item.rule} should fire on {item.day.isoformat()} and does not."
            for item in expected
            if item not in fired
        ]
        problems += [
            f"{month['name']}: {item.rule} fires on {item.day.isoformat()}, which nobody expects."
            for item in fired
            if item not in expected
        ]
    return problems


def demo() -> None:
    """Each recorded month, the alerts it raises, and whether the rules do what the firm expects."""
    data = load()
    for month in data["months"]:
        fired = play(month, data["budget"])
        print(f"{month['name']} ({month['month']}): " + (", ".join(f"{f.rule} on {f.day}" for f in fired) or "none"))
    for line in scenario_problems(data) or ["Every alert fires when it should, and only then."]:
        print(line)


if __name__ == "__main__":
    demo()
