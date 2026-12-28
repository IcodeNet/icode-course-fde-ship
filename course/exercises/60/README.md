# What it will cost

**The goal of this step:** work out, before the firm signs off, what the intake service will cost each month in pounds: the cloud resources in the plan and the model's calls, added in exact decimals and rounded once, so the number the firm budgets for is one nobody has to explain away later.

## Concept

Module 5 makes sure the intake service is private, in the UK and keeps data only as long as it should. Nobody has yet said what it costs. The firm's practice manager asks one question before the handover meeting: "What will this cost us a month?" The pilot's answer was a guess, "about £300", made from the engineer's own bill, which left out the firewall and the model. A guess like that is how a customer ends up surprised by the first invoice, and stops trusting the people who built the service.

This step answers with an **estimate**: each resource in the plan, priced from a price list, plus the model's calls from a recorded week, for a named month.

**Read alongside:** the Forward Deployed newsletter's edition 10, "Handover and hiring" (Tuesday 2 February 2027), as further reading beside [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone).

## Theory

**Where the numbers come from.** The resources come from the plan that Module 5 reads ([step 5.1](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/50/README.md)): each one the plan leaves in place, whether it creates it, changes it or leaves it alone (`no-op`). A resource the plan deletes costs nothing after it, and a data source is only read. The prices come from `prices.json`. **Its prices are invented on purpose**, in pounds, so that the numbers in this lesson never go out of date and never pass for a quote: the real ones are on [AWS's pricing pages](https://aws.amazon.com/pricing/) and [Azure's](https://azure.microsoft.com/en-gb/pricing/). A price list has three kinds of price:

- **per hour**, for a resource that runs: a database, the service's tasks, a load balancer, a NAT gateway (the private network's way out to the hosts step 5.4 allows), the egress firewall. A type that comes in sizes is priced by its size: `aws_db_instance db.t4g.medium` is the database at the size the firm chose, from `instance_class`. A resource that runs several copies is priced for each one: the service runs 2 tasks (`desired_count`).
- **per GB (gigabyte) per month**, for storage: the database's 50 GB (`allocated_storage`).
- **per month**, once: a KMS key (the firm's own encryption key, from step 5.5) and a secret in the secret store (from Module 3).

The rest, a subnet or a security group rule, is free here and is listed as `free`. A type the list does not name at all is refused with `UnknownPrice`, never priced at zero: a zero is the cheapest wrong answer there is.

**Hours in a month.** A cloud bills the hours a resource runs. February 2027 has 672 hours; March has 744, 11% more. A common shortcut is one number for every month: [AWS's Pricing Calculator](https://aws.amazon.com/calculator/calculator-assumptions/) says "The Calculator assumes 730 hours in a month, (365 days in a year x 24 hours in a day / 12 months in year)". That is the right number for a year's average, and the wrong one for a named month: the firm's budget resets each calendar month, so the estimate is for a calendar month. `hours_in` gives the days times 24. A bill counts in UTC (Coordinated Universal Time, which has no summer time), so the UK's change of clock in March does not add or take an hour.

**The model.** The model is not in the plan: it is billed per token, and course 2's [cost ledger](https://github.com/IcodeNet/icode-course-fde-models/blob/main/course/exercises/62/README.md) writes one line per call with what it cost. `ledger.json` is a week of the intake service's calls in staging, from Monday 18 to Sunday 24 January, both days included, added up by day. `model_cost` takes the week's cost per day and scales it to the month. That assumes the next month looks like the recorded week. It is the weakest part of the estimate, and the module's next two steps exist because of it.

**Money is never a float.** A float (Python's `float`, a binary number) cannot hold most decimal fractions exactly: `0.1 + 0.2` is `0.30000000000000004`. Added up over a month of hours and hundreds of lines, those errors move pennies. Python's [`decimal`](https://docs.python.org/3/library/decimal.html) module holds `0.0712` exactly, so `Decimal("0.0712") * 672` is exactly `47.8464`. Prices are read from the file as text and turned into `Decimal` directly, never through a float. Each line keeps every digit; only the **total** is rounded, once, to the penny, half up (`ROUND_HALF_UP`: `0.005` becomes `0.01`). Rounding each line first and adding the rounded lines can be a penny or more out, in either direction. The demo shows each line to the penny for reading, so the lines it prints can differ from the total by a penny.

**What it does not cover.** The estimate covers what the plan and the ledger can see. Data sent out of the network, requests to the document store and log storage are priced by use, not by the plan, and are left out here; the firm's budget (step 6.2) has room for them, and step 6.3's alerts are how the firm finds out if the room is too small.

## Check questions

```question
id: why-calendar-hours
prompt: The firm's budget resets on the first of each month. Why does the estimate for February use 672 hours, not 730?
options:
  - Because AWS bills February at a discount
  - Because February 2027 has 28 days, and a budget for a calendar month is spent in that month's hours
  - Because 730 hours is only for Azure
answer: Because February 2027 has 28 days, and a budget for a calendar month is spent in that month's hours
explanation: >-
  730 is an average over a year. A named month has its own number of hours, from 672 to 744, and the budget is for a
  named month.
```

```question
id: why-decimal
prompt: Why are prices turned into Decimal from the text in the file, not through float?
options:
  - Because Decimal is faster
  - Because a float cannot hold most decimal fractions exactly, so sums of money drift by pennies
  - Because JSON has no numbers
answer: Because a float cannot hold most decimal fractions exactly, so sums of money drift by pennies
explanation: >-
  Decimal("0.0712") is exactly 0.0712. Decimal(0.0712), made from a float, already holds the float's error.
```

```question
id: unknown-price
prompt: The plan adds an aws_instance, which the price list does not name. What does the estimate do?
options:
  - Prices it at zero and carries on
  - Refuses with UnknownPrice, naming the type
  - Uses the database's price instead
answer: Refuses with UnknownPrice, naming the type
explanation: >-
  A missing price priced at zero gives the firm an estimate that is too low, with nothing to say so. Refusing makes
  someone add the price.
```

```question
id: weakest-part
prompt: In your own words, which part of the estimate is the least certain, and what do the next steps do about it?
answer: >-
  The model's calls: they are a recorded week scaled to a month, and real use can be higher. Step 6.2 sets a budget
  with alerts on actual and forecast spend, and step 6.3 tests those alerts on recorded days, so the firm hears
  early if the month costs more than the estimate.
explanation: >-
  An estimate is a starting point. A budget with tested alerts is what tells the firm when it is wrong.
```

## Hands-on

`main.py` gives you `SIZES`, `COUNTS`, `STORAGE`, `PENNY`, `MODEL_LINE`, `UnknownPrice`, `load`, `remaining` and `demo()`, and three files: `plan.json`, `prices.json` and `ledger.json`. Write four functions, and read `test_main.py` first:

- `hours_in(year, month)`: the hours in a calendar month.
- `resource_cost(type_, after, prices, hours)`: one resource for one month, exact.
- `model_cost(ledger, days)`: the ledger's cost per day, for a month of `days`.
- `estimate(plan, prices, ledger, year, month)`: a line per resource, the model, and the total rounded once.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/60`): February 2027 and March 2027, line by line.

## Recap and next

The firm has a number for each month, with every line it is made of and no float in it. **Next:** step 6.2 writes the budget that watches the real bill against it, with alerts on actual and forecast spend to a named person at the firm.
