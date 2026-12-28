# Cost and alerts

**The goal of this step:** apply Module 6's estimate and budgets to [the client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant): each budget at least the estimate with 20% to spare, rounded up, and each with an owner at the firm and an alert on forecast spend, so that the bill is covered by a budget the firm agreed and watched by someone who will act on it.

## Concept

Step 7.6 decides where the intake assistant runs. [Step 6.1](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/60/README.md) prices it, and [step 6.2](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/62/README.md) writes its budgets. This step joins the two. The engineer's first draft set the AWS budget at 450 US dollars, the figure from the pilot, below the service's own estimate, so it would have warned in a normal month. The model's budget sent its alerts to the engineer, so after the handover it would have warned nobody.

## Theory

**The estimate.** `estimate.json` holds step 6.1's estimate for the service's busiest month, 31 days, for each budget, in that budget's own currency: the firm's AWS account is billed in US dollars, and its Azure subscription in pounds.

**Room to spare.** An estimate leaves things out (step 6.1 names data sent out, requests to the document store and log storage). So a budget is at least the estimate plus `HEADROOM`, 20%, rounded **up** to a whole unit: rounding down would leave the budget below the line it was meant to clear. `budget_amount` multiplies before it divides, as step 6.1 does, so an amount that comes out exact stays exact: 2.5 with 20% is 3, not a hair over 3 that rounds up to 4. For the model, 47.03 pounds with 20% is 56.436, so the least budget is 57, and the firm's 60 covers it.

**An owner and an early warning.** Each budget needs an alert that reaches someone in `OWNERS`, Priya Shah or Tom Reid, an alert on actual spend, the record of what has been spent, and an alert on forecast spend, the early warning that step 6.3 tests. `budgets`, given, reads both clouds' budgets into one shape, as step 6.2 does. A budget with no estimate is named too, so a budget nobody priced is not handed over on trust.

## Check questions

```question
id: round-up
prompt: The model's estimate is 47.03 pounds. Why is the least budget 57, not 56?
options:
  - Because budgets must be odd numbers
  - Because 47.03 with 20% is 56.436, and a budget rounded down would sit below the line it must clear
  - Because Azure adds VAT
answer: Because 47.03 with 20% is 56.436, and a budget rounded down would sit below the line it must clear
explanation: >-
  The least budget always covers the estimate with its headroom, so it is rounded up.
```

```question
id: below-estimate
prompt: The AWS budget is 450 US dollars and the estimate 487.43. What would happen in a normal month?
options:
  - Nothing; the budget stops the spending at 450
  - The alerts would fire every month, for a bill that is as expected, and people would learn to ignore them
  - AWS would raise the budget
answer: The alerts would fire every month, for a bill that is as expected, and people would learn to ignore them
explanation: >-
  A budget below the estimate turns every alert into noise. Step 6.3 tests that a quiet month raises nothing.
```

```question
id: why-owner
prompt: In your own words, what does "an owner" mean for a budget, and why is it checked at the handover?
answer: >-
  Someone at the firm whom its alerts reach and who can act on them. After the handover the engineer is gone, so a
  budget whose alerts reach only the engineer warns nobody.
explanation: >-
  Step 7.8 checks the same thing for every account, key and alert.
```

## Hands-on

`main.py` gives you `HEADROOM`, `OWNERS`, `load`, `budgets` and `demo()`, and `plan.json`, `plan-pilot.json` and `estimate.json`. Write two functions, and read `test_main.py` first:

- `budget_amount(estimate, headroom)`: the least budget, rounded up to a whole unit.
- `budget_problems(plan, estimates)`: each budget covers its estimate, with an owner and a forecast alert.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/76`): the firm's budgets pass, and the first draft is refused.

## Recap and next

Each budget covers the estimate with room to spare, and warns the firm early. **Next:** step 7.8 hands the intake assistant over: the runbook against the pipeline, the restore drill and the firm's checklist.
