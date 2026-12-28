"""Tests for step 6.3. Invented months and months written here, played as data: no cloud and no network."""

from datetime import date
from decimal import Decimal

from main import RULES, Fired, Rule, forecast, is_spike, load, play, scenario_problems

DATA = load()
QUIET, CLIMB, SPIKE = DATA["months"]


def d(*costs):
    return [Decimal(str(cost)) for cost in costs]


def month(days, before=(), name="test", when="2027-04", expected=()):
    return {"name": name, "month": when, "before": d(*before), "days": d(*days), "expected": list(expected)}


# forecast: a straight line from the days so far.


def test_the_forecast_is_the_average_so_far_times_the_month():
    assert forecast(d(10, 20), 30) == Decimal("450")
    assert forecast(d(14), 28) == Decimal("392")
    assert forecast([], 31) == Decimal("0")


def test_the_forecast_is_exact():
    assert forecast(d("0.10", "0.20"), 3) == Decimal("0.45")


# is_spike: one day against the days before it.


def test_a_day_more_than_three_times_the_average_is_a_spike():
    assert is_spike(Decimal("120"), d(14, 14, 14), Decimal("3"))
    assert not is_spike(Decimal("42"), d(14, 14, 14), Decimal("3"))  # three times exactly is not more
    assert not is_spike(Decimal("120"), [], Decimal("3"))


def test_the_average_is_of_the_days_before_not_the_day_itself():
    # Against 10, 10 and 10, 50 is a spike. Counted in its own average (10, 10 and 50, about 23.3), it would not be.
    assert is_spike(Decimal("50"), d(10, 10, 10), Decimal("3"))


# play: the recorded months, a day at a time.


def test_a_quiet_month_raises_nothing():
    assert play(QUIET, DATA["budget"]) == []


def test_a_slow_climb_raises_its_alerts_once_each():
    assert play(CLIMB, DATA["budget"]) == [
        Fired(date(2027, 3, 25), "actual 80%"),
        Fired(date(2027, 3, 25), "forecast 100%"),
        Fired(date(2027, 3, 30), "actual 100%"),
    ]


def test_a_spike_raises_the_spike_and_the_forecast_on_the_day_and_the_forecast_only_once():
    assert play(SPIKE, DATA["budget"]) == [
        Fired(date(2027, 4, 9), "forecast 100%"),
        Fired(date(2027, 4, 9), "spike"),
        Fired(date(2027, 4, 23), "actual 80%"),
        Fired(date(2027, 4, 30), "actual 100%"),
    ]


def test_an_actual_alert_fires_above_its_line_not_on_it():
    rules = (Rule("actual 100%", "actual", percent=Decimal("100")),)
    assert play(month([50, 50]), Decimal("100"), rules) == []
    assert play(month([50, "50.01", 10]), Decimal("100"), rules) == [Fired(date(2027, 4, 2), "actual 100%")]


def test_a_forecast_alert_fires_again_only_after_it_dips_back():
    rules = (Rule("forecast 100%", "forecast", percent=Decimal("100")),)
    # A 30-day month and a budget of 300: the forecast is above 300 while the average is above 10. It is above on day
    # 1 (20), falls to or below the line from day 2, and is above again on day 6 (80 over 6 days).
    days = [20, 0, 0, 0, 30, 30, 0, 0, 0, 0]
    assert play(month(days), Decimal("300"), rules) == [
        Fired(date(2027, 4, 1), "forecast 100%"),
        Fired(date(2027, 4, 6), "forecast 100%"),
    ]


def test_a_forecast_exactly_on_the_budget_is_not_above_it():
    rules = (Rule("forecast 100%", "forecast", percent=Decimal("100")),)
    march = month([0] * 30 + [520], when="2027-03")
    assert forecast(march["days"], 31) == Decimal("520")
    assert play(march, Decimal("520"), rules) == []


def test_three_times_an_average_that_does_not_divide_exactly_is_not_a_spike():
    # The average of 0.01, 0 and 0 is 0.00333...; three times it is exactly 0.01, which is not more than 0.01.
    assert not is_spike(Decimal("0.01"), d("0.01", 0, 0), Decimal("3"))
    assert is_spike(Decimal("0.02"), d("0.01", 0, 0), Decimal("3"))


def test_fewer_days_than_the_window_are_all_counted():
    rules = (Rule("spike", "spike", factor=Decimal("3"), window=7),)
    # Day 5 against all four days before it (average 32.5), not the last three: 40 is no spike.
    assert play(month([100, 10, 10, 10, 40]), Decimal("1000"), rules) == []


def test_a_forecast_on_its_line_is_not_above_it():
    rules = (Rule("forecast 100%", "forecast", percent=Decimal("100")),)
    assert play(month([10, 10]), Decimal("300"), rules) == []


def test_the_month_to_date_includes_the_day_itself():
    rules = (Rule("actual 80%", "actual", percent=Decimal("80")),)
    assert play(month([81]), Decimal("100"), rules) == [Fired(date(2027, 4, 1), "actual 80%")]


def test_a_spike_early_in_a_month_is_measured_against_the_month_before():
    rules = (Rule("spike", "spike", factor=Decimal("3"), window=3),)
    found = play(month([40, 12], before=[100, 10, 10, 10]), Decimal("1000"), rules)
    # Day 1 against the last 3 days before it (10, 10, 10), not the 100 four days back; day 2 against 10, 10, 40.
    assert found == [Fired(date(2027, 4, 1), "spike")]


def test_every_spike_day_fires():
    rules = (Rule("spike", "spike", factor=Decimal("3"), window=2),)
    found = play(month([10, 10, 100, 10, 10, 100]), Decimal("1000"), rules)
    assert found == [Fired(date(2027, 4, 3), "spike"), Fired(date(2027, 4, 6), "spike")]


def test_rules_on_one_day_keep_their_order():
    found = play(month([500]), Decimal("520"), RULES)
    assert [item.rule for item in found] == ["actual 80%", "forecast 100%"]


# scenario_problems: the rules against what the firm expects.


def test_the_firms_rules_do_what_it_expects():
    assert scenario_problems(DATA) == []


def test_an_expected_alert_that_does_not_fire_and_one_nobody_expects_are_named():
    data = {
        "budget": Decimal("100"),
        "months": [
            month(
                [90, 20],
                name="a test month",
                expected=[{"day": "2027-04-02", "rule": "actual 80%"}, {"day": "2027-04-02", "rule": "actual 100%"}],
            )
        ],
    }
    assert scenario_problems(data) == [
        "a test month: actual 80% should fire on 2027-04-02 and does not.",
        "a test month: actual 80% fires on 2027-04-01, which nobody expects.",
        "a test month: forecast 100% fires on 2027-04-01, which nobody expects.",
    ]


def test_the_right_alert_on_the_wrong_day_is_both_missing_and_unexpected():
    data = {"budget": Decimal("100"), "months": [month([81], expected=[{"day": "2027-04-02", "rule": "actual 80%"}])]}
    found = scenario_problems(data, (Rule("actual 80%", "actual", percent=Decimal("80")),))
    assert found == [
        "test: actual 80% should fire on 2027-04-02 and does not.",
        "test: actual 80% fires on 2027-04-01, which nobody expects.",
    ]
