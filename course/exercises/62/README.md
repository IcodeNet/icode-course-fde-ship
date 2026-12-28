# Budgets and alerts as code

**The goal of this step:** write the firm's monthly budgets in AWS and in Azure as Terraform, each with an alert on actual spend and one on forecast spend that reach a named person at the firm, and refuse a plan whose budgets would warn too late or warn nobody, so that the first person to hear about a bill that is running high is someone who can act on it.

## Concept

Step 6.1 gives the firm an estimate: £465.72 for February 2027. An estimate is a guess about the future, and nothing yet watches the real bill against it. The pilot had one budget, made by hand in the console: it emailed the engineer when the month's spend passed 100%. By then the money was spent, and the person told was not the person who pays.

The firm wants the opposite: a warning while there is still time to act, sent to its own people. This step writes that as code and checks it from the plan, as Module 5 checks the network.

**Read alongside:** the Forward Deployed newsletter's edition 10, "Handover and hiring" (Tuesday 2 February 2027), as further reading beside [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone).

## Theory

**A budget warns; it does not stop.** A budget is an amount for a period, a month here, and a set of **alerts**: a line, as a percentage of the amount, and who is told when spend crosses it. It never switches anything off. Microsoft's [tutorial on budgets](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets) says it plainly: "Resources aren't affected, and your consumption isn't stopped." So an alert is only as good as the person it reaches.

**Actual and forecast.** An alert on **actual** spend fires when what has been spent so far this month crosses its line. An alert on **forecast** spend fires when what the month is on course to cost crosses it. Microsoft: "Forecasted alerts provide advanced notification that your spending trends are likely to exceed your budget." An actual alert at 100% fires once the whole budget is gone; a forecast alert at 100% can fire in the first week, while the cause can still be found and fixed. The firm wants both: actual alerts at 80% and 100% as a record, and a forecast alert at 100% as the early warning. Step 6.3 plays recorded months through these rules to show when each one fires.

**The firm's two budgets.** The service runs on AWS, and the model on Azure (Module 5), so each cloud has a budget. In Terraform:

- **AWS:** `aws_budgets_budget` ([provider page](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/budgets_budget)). `budget_type` "COST" watches money; the other types watch usage, such as hours, which is not what the firm pays attention to. Each `notification` block has a `notification_type`, which "Can be `ACTUAL` or `FORECASTED`", a `threshold` with a `threshold_type` that "Can be `PERCENTAGE` OR `ABSOLUTE_VALUE`", a `comparison_operator` (`LESS_THAN`, `EQUAL_TO` or `GREATER_THAN`) and the people told, in `subscriber_email_addresses` or as SNS topics (Amazon's message service, which passes the alert on to another system). The firm's AWS account is billed in US dollars, so its budget is 520 USD.
- **Azure:** `azurerm_consumption_budget_resource_group` ([provider page](https://registry.terraform.io/providers/hashicorp/azurerm/latest/docs/resources/consumption_budget_resource_group)), a budget for one resource group, the model's. Its `notification` blocks have a `threshold_type` whose "allowed values are `Actual` and `Forecasted`. Default is `Actual`." Its `threshold` "is always percent", its `operator` is `EqualTo`, `GreaterThan` or `GreaterThanOrEqualTo`, its people are in `contact_emails`, and `enabled` "Defaults to `true`."

`alerts` reads both into one shape, `Alert`: actual or forecast, a percentage and the emails. An AWS threshold given as an absolute value becomes a percentage of `limit_amount` (400 of 500 is 80%). A missing Azure `threshold_type` is actual, as the provider says, never guessed to be a forecast. An alert that is switched off, or that fires when spend goes *below* or exactly *to* a line, is not a warning of a rising bill, so it is left out and does not count towards the alerts the firm needs.

**To a named person.** Every alert must reach at least one of the two people who own the firm's bill, in `OWNERS`: Priya Shah, the IT manager, and Tom Reid, the practice manager. An address is compared whole, so `priya.shah@acme-law.example.attacker.example` is not Priya. An alert that goes only to the engineer who built the service, or only to an SNS topic, reaches nobody at the firm. After the handover, the engineer's inbox is not watched by anyone who pays.

**What the check does not see.** It reads the plan, not the account: a budget made by hand in the console is invisible to it, which is one more reason to write budgets as code. It knows the resource-group budget, which is how the firm scopes the model; Azure's subscription and management-group budgets (`azurerm_consumption_budget_subscription` and others) are not read. It does not compare the amount with the estimate: the two clouds bill in different currencies here, and setting the amount is the firm's decision.

## Check questions

```question
id: forecast-early
prompt: The pilot's budget had one alert, on actual spend at 100%. What is wrong with it?
options:
  - Nothing; 100% is the right line
  - It fires only once the whole month's budget is spent, when it is too late to change anything
  - AWS does not allow alerts at 100%
answer: It fires only once the whole month's budget is spent, when it is too late to change anything
explanation: >-
  An alert on forecast spend fires when the month is on course to go over, which can be in its first week.
```

```question
id: budget-stops
prompt: The month's spend passes the budget. What does the budget do to the service?
options:
  - Stops it until next month
  - Nothing; it sends its alerts, and the resources keep running
  - Moves it to a cheaper size
answer: Nothing; it sends its alerts, and the resources keep running
explanation: >-
  Microsoft: "Resources aren't affected, and your consumption isn't stopped." A budget is a warning, so who it reaches
  matters.
```

```question
id: azure-default
prompt: An Azure budget's notification block has no threshold_type. What does it watch?
options:
  - Actual spend, the provider's default
  - Forecast spend
  - Nothing until a type is set
answer: Actual spend, the provider's default
explanation: >-
  The provider says the default is Actual, so the check reads it that way and still asks for a forecast alert.
```

```question
id: named-person
prompt: In your own words, why must each alert reach Priya Shah or Tom Reid, not the engineer who built the service?
answer: >-
  After the handover the engineer no longer runs the service or pays the bill, so an alert sent only to them reaches
  nobody who can act. The firm's own IT manager or practice manager can find the cause and decide what to do.
explanation: >-
  Step 6.5 checks the same thing for every account, key and alert at the handover.
```

## Hands-on

`main.py` gives you `BUDGETS`, `PREFIXES`, `RISING`, `OWNERS`, `Alert`, `load`, `in_plan` and `demo()`, and two recorded plans: `plan.json`, the firm's budgets, and `plan-pilot.json`, the pilot's one budget. Write three functions, and read `test_main.py` first:

- `alerts(type_, after)`: one budget's alerts, the same for both clouds.
- `alert_problems(address, found)`: an actual alert, a forecast alert, and each one reaching someone at the firm.
- `budget_problems(plan)`: a budget for each cloud, watching cost, with its alerts checked.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/62`): the firm's budgets pass, and the pilot's is refused three times.

## Recap and next

Each cloud has a budget written as code, with an early warning that reaches the firm. **Next:** step 6.3 plays recorded months through the alert rules, so the firm knows each alert fires when it should, once, and not when it should not.
