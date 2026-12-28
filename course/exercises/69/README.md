# Recap: what we learned

**The goal of this step:** go back over Module 6 in one place, so that you can explain to the firm, step by step, what the service will cost, who hears when the bill runs high, and how its own team runs, restores and owns the service without us.

Module 6 makes the bill and the running of the intake service the firm's: an estimate in pounds from the plan and the model's ledger, a budget in each cloud with an early warning to a named person, alert rules tested on recorded months, a runbook checked against the pipeline, and a restore drill and handover that the firm's own people have done. This recap goes back over each step: the problem, our approach, and what a team does at work.

**Read alongside:** the Forward Deployed newsletter's edition 10, "Handover and hiring" (Tuesday 2 February 2027), as further reading beside [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone).

There is no hands-on in this step. `notes.md` is yours to fill in.

## What each step solved

### 6.1 · What it will cost

- **The problem.** The pilot's cost was a guess from the engineer's own bill, without the firewall or the model.
- **Our approach.** Each resource the plan leaves in place, priced per hour, per GB per month or per month from a price list, with the real hours of the calendar month; the model's calls from course 2's ledger, scaled from a recorded week; all in `Decimal`, with the total rounded once to the penny, and a resource with no price refused, never priced at zero.
- **In production?** Yes, with each cloud's own prices: many teams run a cost tool on the plan in CI, so a pull request says what it adds to the bill before it is merged.

### 6.2 · Budgets and alerts as code

- **The problem.** The pilot's one budget warned the engineer after the money was spent.
- **Our approach.** An AWS budget and an Azure budget in Terraform, read into one shape, each watching cost, with an alert on actual spend and one on forecast spend, each reaching Priya Shah or Tom Reid at the firm.
- **In production?** Yes: budgets live in the same repository as the rest of the infrastructure, reviewed like it, and an alert also goes to a team channel or ticket queue, as well as to a named person.

### 6.3 · Alert rules you have tested

- **The problem.** An alert nobody has tested never fires, fires every day, or fires too late.
- **Our approach.** Recorded months played a day at a time: an actual alert once a month, a forecast alert only when it crosses its line again, a spike rule against the week before; a quiet month, a slow climb and a spike, each with the alerts it must raise.
- **In production?** Yes, with the cloud's own forecasts and anomaly detection beside the firm's rules, and the recorded months grown from real ones whenever an alert surprises someone.

### 6.4 · The runbook

- **The problem.** The pilot's runbook named a workflow the pipeline never had, and left out an input its rollback needs.
- **Our approach.** A runbook as data, one entry per task and per alert, each with its command, roles and check; every `gh workflow run` command checked against the pipeline's workflows and their inputs.
- **In production?** Yes, often kept beside the code and checked in CI, so a change to a workflow that breaks a runbook entry fails its pull request.

### 6.5 · A restore drill and the handover

- **The problem.** The pilot's one restore went into the live database, was never timed and lost the audit log.
- **Our approach.** A drill into a new instance, timed from the failure until the service was checked, against a recovery time objective of 2 hours and a recovery point objective of 15 minutes, counted table by table; then every account, key and alert owned by the firm, and every runbook entry run by someone there.
- **In production?** Yes, on a calendar and after every change to the database, with checksums as well as counts, and the handover signed off by the firm's IT provider.

## Check questions

```question
id: recap-forecast
prompt: Which two Module 6 steps make sure the firm hears about a bill running high while it can still act?
options:
  - 6.1 and 6.5, the estimate and the drill
  - 6.2 and 6.3, a forecast alert to a named person, tested on months where it must fire and where it must not
  - 6.4 and 6.5, the runbook and the handover
answer: 6.2 and 6.3, a forecast alert to a named person, tested on months where it must fire and where it must not
explanation: >-
  Step 6.2 asks for the alert; step 6.3 shows that it fires once, on the right day.
```

```question
id: recap-owner
prompt: Steps 6.2 and 6.5 both refuse something that reaches only the engineer. What is the same mistake in both?
options:
  - Using the wrong cloud
  - Leaving with the builder something the customer needs after the handover, such as an alert in step 6.2, or an account or a key in step 6.5
  - Rounding the estimate too early
answer: Leaving with the builder something the customer needs after the handover, such as an alert in step 6.2, or an account or a key in step 6.5
explanation: >-
  After the handover, anything that still depends on the builder is a way for the service to fail with nobody there.
```

```question
id: recap-try
prompt: In your own words, why does Module 6 end with things the firm's own people have done, not things the engineer has written?
answer: >-
  A runbook, a restore or a handover is only shown to work when the people who will rely on it have done it. The
  drill and the runs by the firm's staff are the evidence that the service can be run without us; documents alone
  are a promise.
explanation: >-
  The capstone, Module 7, hands over the intake assistant the same way.
```

## Further reading

- [AWS's Pricing Calculator assumptions](https://aws.amazon.com/calculator/calculator-assumptions/), [AWS's pricing pages](https://aws.amazon.com/pricing/) and [Azure's](https://azure.microsoft.com/en-gb/pricing/), and Python's [`decimal`](https://docs.python.org/3/library/decimal.html)
- [aws_budgets_budget](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/budgets_budget) and [azurerm_consumption_budget_resource_group](https://registry.terraform.io/providers/hashicorp/azurerm/latest/docs/resources/consumption_budget_resource_group)
- [Best practices for AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-best-practices.html), [Azure's tutorial on budgets](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets) and [AWS Cost Anomaly Detection](https://docs.aws.amazon.com/cost-management/latest/userguide/manage-ad.html)
- [`gh workflow run`](https://cli.github.com/manual/gh_workflow_run), and AWS's paper on [disaster recovery](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/business-continuity-plan-bcp.html)
- [Course 2's cost ledger](https://github.com/IcodeNet/icode-course-fde-models/blob/main/course/exercises/62/README.md), [course 5's alert rules as tested code](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/course/exercises/68/README.md) and [course 1's handover note](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/67/README.md)
- [Course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone), whose Module 6 assembles a whole engagement's handover pack

**Next:** Module 7, the capstone, coming soon ([course plan](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/docs/course-plan.md)), puts every module together in the acme-law client intake assistant, deployed in the firm's environment and handed over.
