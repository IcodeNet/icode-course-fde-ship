# Alert rules you have tested

**The goal of this step:** play recorded months of daily costs through the firm's alert rules, a day at a time, and check that each month raises exactly the alerts the firm expects on exactly the days it expects them, so that the firm knows its alerts fire when they should, once, and stay quiet when they should.

## Concept

Step 6.2 writes the firm's budget alerts and checks that each one exists and reaches someone. It cannot say *when* one fires. An alert rule nobody has tested fails in one of three ways: it never fires, it fires every day until people stop reading it, or it fires the day after the money has gone. Each of the three is found the first time it matters, by the customer.

[Course 5's step 6.5](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/course/exercises/68/README.md) tests quality alerts this way, against recorded hours. This step does the same for money, against recorded days.

**Read alongside:** the Forward Deployed newsletter's edition 10, "Handover and hiring" (Tuesday 2 February 2027), as further reading beside [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone).

## Theory

**The rules.** `RULES` holds the firm's four: step 6.2's three alerts on its AWS budget of 520 US dollars (actual spend above 80% and above 100%, and forecast spend above 100%), and a **spike** rule, for a single expensive day, such as a test left running over a weekend: a day that costs more than 3 times the average of the 7 days before it. A monthly budget can take a week to notice one bad day; a spike rule notices it that day. "Above" means more than: spend exactly on a line does not cross it, as AWS's `GREATER_THAN` says.

**How often each one fires.** AWS's [best practices for budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-best-practices.html) say how its two kinds behave, and `play` does the same:

- "Actual alerts are only sent out once per budget, per budget period, when a budget first reached the actual alert threshold." Spend in a month only goes up, so an actual rule fires on the first day it is crossed and never again that month.
- Forecast alerts "might alert more than once in a budgeted period if the forecasted values exceed, dip below, and then exceed the alert threshold again during the budgeted period." So a forecast rule fires on a day it is above its line and the day before was not. It fires again only after the forecast has fallen back, never every day it stays above. A rule that fires every day says the same thing thirty times, and by the third day nobody reads it.
- A spike rule fires on every day that is a spike: each one is a separate event.

**A straight-line forecast.** `forecast` takes the average of the days so far times the days in the month. That is simple and honest, and it has two weaknesses the recorded months show. Early in a month it overreacts: one expensive day in the first fortnight sends it far over. And it is slow to see a steady climb, because the cheap first days hold the average down: in the slow climb, it crosses on the same day as the 80% actual alert. AWS's own forecasts are a model of their own, and AWS "requires approximately 5 weeks of usage data to generate budget forecasts"; the firm's forecast alert is not triggered "until you have enough historical usage information". That is why the spike rule is there as well, and why the rules are tested on months, not trusted.

**Recorded months.** `months.json` holds three invented months of the firm's daily AWS costs, in US dollars, each with the alerts it must raise and the days:

- **a quiet month**, February 2027, $354: no alert at all. A rule that fires here is noise.
- **a slow climb**, March 2027, from $12 a day to $24, $558 in all: the 80% alert and the forecast alert on the 25th, and the 100% alert on the 30th, each once.
- **a spike**, April 2027, $14 a day with one day of $120 on the 9th: the spike alert and the forecast alert that day, and the forecast alert only that once although it stays above its line all month; then the 80% and 100% alerts as the month catches up.

Each month also carries the 7 days before it (`before`), so a spike on the 1st is measured against the end of the month before. `scenario_problems` plays each month and names every expected alert that did not fire and every alert nobody expected. The right alert on the wrong day is both.

**What it does not cover.** The billing data itself arrives late: AWS's billing data "is updated at least once per day", and Azure's budgets "are evaluated against these costs every 24 hours" ([Microsoft's tutorial](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets)). A recorded day is a whole day; in production an alert comes up to a day after the spend. In production, AWS also offers [Cost Anomaly Detection](https://docs.aws.amazon.com/cost-management/latest/userguide/manage-ad.html), which "uses machine learning models to detect and alert on anomalous spend patterns"; the spike rule here is the simple version a person can read and test.

## Check questions

```question
id: forecast-once
prompt: In the spike month, the forecast stays above the budget from the 9th to the end. How many times does the forecast alert fire?
options:
  - Once, on the 9th
  - Every day from the 9th, 22 times
  - Never, because actual spend passes the budget anyway
answer: Once, on the 9th
explanation: >-
  A forecast alert fires when the forecast crosses its line. It fires again only after the forecast has dipped back
  below and crossed again; a rule that repeats every day is soon ignored.
```

```question
id: on-the-line
prompt: The month to date is exactly 80% of the budget. Does the actual 80% alert fire?
options:
  - Yes, the line is reached
  - No, it fires only when spend is above the line
  - Only if the forecast is above 100% too
answer: No, it fires only when spend is above the line
explanation: >-
  The firm's alerts use GREATER_THAN, so the line itself is not crossed. A test pins it so the rule and the budget
  agree.
```

```question
id: why-quiet
prompt: Why does the firm test a quiet month, in which nothing should happen?
options:
  - To check the file loads
  - Because a rule that fires in a quiet month is noise, and noise teaches people to ignore alerts
  - Because quiet months cost more
answer: Because a rule that fires in a quiet month is noise, and noise teaches people to ignore alerts
explanation: >-
  An alert that should stay quiet is tested as carefully as one that should fire.
```

```question
id: why-spike-rule
prompt: In your own words, why does the firm have a spike rule as well as the forecast alert?
answer: >-
  A straight-line forecast reacts to an expensive day only as much as that day moves the average, and AWS's own
  forecast needs weeks of history. A rule that compares a day with the week before it names the bad day itself, the
  same day, whatever the month's total does.
explanation: >-
  Each rule is good at a different shape of bill: a spike, a climb, or a month that simply costs more than the estimate.
```

## Hands-on

`main.py` gives you `Rule`, `Fired`, `RULES`, `load` and `demo()`, and the recorded months in `months.json`. Write four functions, and read `test_main.py` first:

- `forecast(so_far, days_in_month)`: the month's cost on a straight line.
- `is_spike(cost, previous, factor)`: one day against the days before it.
- `play(month, budget, rules)`: the alerts a month raises, a day at a time.
- `scenario_problems(data, rules)`: the rules against what the firm expects.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/64`): each month and its alerts.

## Recap and next

The firm's alerts are tested on the months they must handle, and each fires once, on its day. **Next:** step 6.4 writes the runbook: what to do when each alert fires, and every other task the firm's team must be able to do without us.
