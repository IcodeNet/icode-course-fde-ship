# A restore drill and the handover

**The goal of this step:** show that the firm can get its data back, with a restore drill from a backup into a new database timed against the firm's own targets and checked table by table, and then hand the service over: every account, key and alert owned by someone at the firm, and every runbook entry run by someone there, so that on the day after the handover the service is the firm's, not ours.

## Concept

Step 6.4 writes the runbook, and checks that each command fits the pipeline. A runbook nobody has followed is still a guess, and of all its entries the restore is the one nobody tries until the day it is needed. The pilot's one restore went into the live database, took most of an afternoon, brought back the night before's data and lost the audit log on the way. Nobody had timed it, so nobody could say whether that was acceptable.

The firm now has two numbers for it, and a drill that measures both. Then comes the handover itself: the last check that nothing the service needs still belongs to the people who built it.

**Read alongside:** the Forward Deployed newsletter's edition 10, "Handover and hiring" (Tuesday 2 February 2027), as further reading beside [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone), whose Module 6 assembles a whole engagement's handover pack.

## Theory

**Two targets.** AWS's paper on [disaster recovery](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/business-continuity-plan-bcp.html) defines both:

- the **recovery time objective (RTO)**: "the maximum acceptable delay between the interruption of service and restoration of service". The firm's is 2 hours.
- the **recovery point objective (RPO)**: "the maximum acceptable amount of time since the last data recovery point", that is, how much of the most recent work a restore may lose. The firm's is 15 minutes.

Both are "defined by the organization": they are the firm's decision about what it can live with, not a cloud's setting. The engineer's job is to show whether the service meets them.

**The drill.** `drill.json` is the log of the drill on Wednesday 10 February 2027. The drill pretends the database failed at 10:00, restores it to 09:55 with step 6.4's `restore.yml` (a point-in-time restore, from step 5.1), into a **new** instance, `acme-law-intake-drill-20270210`. Step 5.1 explains why: a restore into the live database's own resource destroys it first. `drill_problems` checks:

- **into a new instance.** "restored" must not be "live".
- **the time down.** From the failure until the restored database was checked and the service moved across to it (`checked_at`), 1 hour 21 minutes. Not until the database first came up (`available_at`, 10:48): a database nobody has checked is not the service back. And not from when someone asked for the restore (`requested_at`, 10:06): the firm's clock starts when it stopped working.
- **the data lost.** From the restore point to the failure, 5 minutes.
- **the rows.** Each table counted in the backup and in the restore. A table missing from the restore is a loss, even when every other count matches: the pilot's restore lost `audit_entries`, Module 4's audit log.

Every time carries its time zone (UTC here, Coordinated Universal Time), and one without is refused, as in step 5.5: a time read in the computer's own zone can be an hour out in summer.

**The handover.** `handover.json` lists everything the firm takes over: its AWS account, its Azure subscription, its GitHub organisation, its key and its secret, and the two budgets whose alerts step 6.2 sends. Each has an owner, and each owner must be someone at the firm (an address that ends with `@acme-law.example`, compared whole, in any case): an account the engineer still owns is an account the firm cannot close, pay for or recover without them. Then every entry of step 6.4's runbook must have been run by someone at the firm (`tried`): a run by the engineer, however recent, shows only that the engineer can do it. The pilot's proposed handover leaves the GitHub organisation and the model's secret with the engineer, and lists two entries the firm has never run.

**What the drill does not show.** One drill shows one restore, on one day, of one size. The firm repeats it after any change to the database or the pipeline, and on a calendar, and the row counts say that the tables came back, not that every row is the same: a production drill also compares a checksum of each table, or a sample of rows, with the backup's.

## Check questions

```question
id: rto-clock
prompt: The database fails at 10:00, the restore is requested at 10:06, the new database is up at 10:48 and checked at 11:21. How long was the service down, for the RTO?
options:
  - 42 minutes, from the request until the database was up
  - 48 minutes, until the database was up
  - 1 hour 21 minutes, from the failure until it was checked and in use
answer: 1 hour 21 minutes, from the failure until it was checked and in use
explanation: >-
  The RTO is from the interruption until the service is restored. A database that is up and not yet checked is not
  the service back.
```

```question
id: rpo-meaning
prompt: The restore point is 09:55 and the failure 10:00. What does the RPO measure here?
options:
  - The 5 minutes of work after the restore point, which the restore loses
  - How long the restore takes
  - How many tables there are
answer: The 5 minutes of work after the restore point, which the restore loses
explanation: >-
  Everything written between the restore point and the failure is not in the restored database. The firm accepts up to
  15 minutes of it.
```

```question
id: engineer-owned
prompt: Everything works, but the GitHub organisation is still owned by the engineer who built the service. Why is the handover refused?
options:
  - Because GitHub charges more for it
  - Because the firm cannot manage, pay for or recover what it does not own, and the engineer may not be there
  - Because the organisation is in the wrong region
answer: Because the firm cannot manage, pay for or recover what it does not own, and the engineer may not be there
explanation: >-
  After the handover the firm must be able to run everything without asking us, starting with who owns it.
```

```question
id: tried-by-firm
prompt: In your own words, why must someone at the firm have run each runbook entry, when the engineer has already run them all?
answer: >-
  A run by the engineer shows that the engineer can do it. The runbook is for the firm's own people, so only their
  run shows that the words are enough without us, and it is where a wrong command or a missing permission is found.
explanation: >-
  The same idea as the drill: a step is shown to work only by doing it, by the people who will need it.
```

## Hands-on

`main.py` gives you `RTO`, `RPO`, `FIRM`, `load`, `in_words`, `moment` and `demo()`, and the files: `drill.json` and `drill-pilot.json`, `handover.json` and `handover-pilot.json`, and step 6.4's `runbook.json`. Write three functions, and read `test_main.py` first:

- `drill_problems(drill, rto, rpo)`: the restore against the firm's targets, table by table.
- `is_firms(email)`: whether an address belongs to someone at the firm.
- `handover_problems(handover, runbook)`: everything owned by the firm, and every entry run by the firm.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/68`): the firm's drill and handover pass, and the pilot's are refused.

## Recap and next

The firm has restored its own data within its targets, owns everything the service needs and has run every task in the runbook. **Next:** step 6.6 goes back over Module 6 in one place.
