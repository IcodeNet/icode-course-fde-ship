# The infrastructure

**The goal of this step:** apply Module 5 to [the client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant) in one check of its Terraform plan: every resource in a UK region and the model's prompts processed there, nothing reachable from the internet, the service's way out limited to its three hosts, and a declined enquiry's documents deleted after 30 days, so that the brief's promises about where data lives are true before anything is created.

## Concept

Step 7.5 proves who touched an enquiry. This step proves where it lives. [Module 5](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/50/README.md) checks each concern on its own plan. The capstone has one plan, `plan.json`, for everything the intake assistant runs on, and the pilot's plan for comparison. Its worst mistake is the easiest to miss: a model account in Sweden Central, with a Global deployment, so every enquiry's text left the UK on the way to the model.

## Theory

**In the UK.** `residency_problems` reads each resource's `region` or `location` as [step 5.2](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/52/README.md) does, and refuses one outside `UK_REGIONS` or with no region. A model deployment has no location of its own: it is in its account's. What it has is a type, and only `Standard` and `ProvisionedManaged` process prompts within the Azure geography (`IN_GEOGRAPHY`, from step 5.2). The type is not the whole answer, though: a model is offered as a Standard deployment only in some regions, and Microsoft's [model table](https://learn.microsoft.com/en-us/azure/ai-foundry/foundry-models/concepts/models-sold-directly-by-azure) changes. The course does not say which models are offered as Standard in UK South. So every deployment needs a recorded decision, in `decisions.json`, that someone at the firm checked its model on that table before the plan was applied, as step 5.2 asks for global services.

**Nothing open.** `boundary_problems` refuses a database with a public address ([step 5.3](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/54/README.md)), and one that does not say it is private: `publicly_accessible` must be written as false. A value Terraform knows only after apply (marked in `after_unknown`, read by `unknown`) gets its own message, because the plan cannot say which way it will go. It also refuses a model account that can be reached from the internet: `public_network_access_enabled` must be false, written in the plan, because a setting left out takes the provider's default, which is on.

**Three hosts out.** The egress firewall's allow-list must be exactly the three hosts of [step 5.4](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/56/README.md), `ALLOW`, by full name: the database, the secret store and the model account. An extra entry is named, so the pilot's `.openai.azure.com`, which lets the service reach any Azure OpenAI account in any region, is refused. A missing host is named too: the service would fail to start. A deny-list allows none of them.

**Thirty days.** The brief says a declined enquiry is deleted 30 days after the decision. [Step 5.5](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/58/README.md) deletes the database's rows; the documents in the bucket need their own rule, an enabled S3 lifecycle rule whose `expiration` is 30 days. The firm keeps a declined enquiry's documents under `declined/` (`DECLINED`), so the rule must cover them: `covers_declined`, given, accepts only a filter by prefix alone, or the rule's own older `prefix`, that starts with `declined/`. A rule for `unrelated/` deletes the wrong files; so does one with no filter, an empty prefix or a shorter one such as `decl`, because the bucket holds every enquiry's documents and those rules would delete the documents of matters the firm took on; and one filtered by tag or size deletes only some of the right ones. None of them counts. A prefix inside `declined/`, such as `declined/2027/`, counts, though it covers only part of the folder: a reviewer reads the prefix. A lifecycle rule counts its days from when each file was created, so this holds only if the documents are moved under `declined/` when the enquiry is declined.

## Check questions

```question
id: deployment-location
prompt: A model deployment has no location setting. How does the check decide whether its prompts stay in the UK?
options:
  - It assumes the UK
  - By its type, which must be Standard or ProvisionedManaged, with its account in a UK region, and a recorded check that its model is offered that way there
  - By the model's name
answer: By its type, which must be Standard or ProvisionedManaged, with its account in a UK region, and a recorded check that its model is offered that way there
explanation: >-
  The account's location says where it is; the type says where prompts may be processed; the recorded check covers
  what the plan cannot show.
```

```question
id: wildcard-host
prompt: The pilot's allow-list holds .openai.azure.com. Why is it refused?
options:
  - Because the dot is a typing mistake
  - Because it allows every Azure OpenAI account in every region, not only the firm's account in UK South
  - Because Azure OpenAI is not allowed at all
answer: Because it allows every Azure OpenAI account in every region, not only the firm's account in UK South
explanation: >-
  A domain list by full name allows exactly the firm's account; a leading dot allows every name that ends that way.
```

```question
id: default-on
prompt: In your own words, why must public_network_access_enabled be written as false, rather than left out?
answer: >-
  A setting left out takes the provider's default, and for this one the default is on. Writing false in the plan makes
  the intent visible and checkable, and a later change to it shows in review.
explanation: >-
  Step 5.3 treats a missing Block Public Access setting the same way: missing counts as on.
```

## Hands-on

`main.py` gives you `UK_REGIONS`, `IN_GEOGRAPHY`, `ALLOW`, `RETENTION_DAYS`, `DECLINED`, `load`, `in_plan`, `targets`, `unknown`, `covers_declined` and `demo()`, and `plan.json`, `plan-pilot.json` and `decisions.json`. Write two functions, and read `test_main.py` first:

- `residency_problems(plan, decisions)`: every resource in the UK, the model's processing included.
- `boundary_problems(plan)`: nothing open, three hosts out, and documents deleted after 30 days.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/75`): the intake assistant's plan passes, and the pilot's is refused seven times.

## Recap and next

The plan keeps the firm's data in the UK, private, and only as long as the brief says. **Next:** step 7.7 prices the intake assistant and sets its budgets.
