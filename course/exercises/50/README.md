# Reading a Terraform plan

**The goal of this step:** read a Terraform plan as data, and refuse one that would destroy a database, so that nothing in the firm's cloud account is created, changed or lost before someone has seen exactly what will happen. Every check in Module 5 reads the same plan.

## Concept

Module 4 decides who may use the intake service. It still says nothing about *where* the service runs: which network, which region, who can reach it and what it can reach. The firm's IT provider will not accept "I clicked it together in the console". They want the whole set-up written down, reviewed like code, and checked before it exists. That is **infrastructure as code**, and the firm's tool for it is [Terraform](https://developer.hashicorp.com/terraform/intro).

The pilot had none of this. Its database was created by hand, and one afternoon someone "restored yesterday's data" by editing the database's settings. That edit would have thrown the live database away and put in its place a new one rebuilt from backups, without the morning's enquiries. This step reads what Terraform says it will do, before it does it.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), as further reading on securing.

## Theory

**Resources, variables and a plan.** A Terraform file lists **resources**, each one thing in the cloud: a network, a database, a firewall rule. Each has a type (`aws_db_instance`, an Amazon RDS database, AWS's managed database service), a name the firm chooses (`intake`), and settings. Together they make an **address**, `aws_db_instance.intake`. **Variables** are the inputs the files are written with, such as the region (`eu-west-2`, AWS's London region) or the firm's office networks. A resource for the intake database looks like this:

```hcl
resource "aws_db_instance" "intake" {
  identifier        = "acme-law-intake"
  engine            = "postgres"
  instance_class    = "db.t4g.medium"
  allocated_storage = 50
  storage_encrypted = true
  region            = var.region
}
```

`terraform plan -out=tfplan` compares the files with what exists and writes a **plan**: every change it would make. `terraform apply tfplan` makes exactly those changes, and nothing else. In between, `terraform show -json tfplan` prints the plan as JSON ([JSON output format](https://developer.hashicorp.com/terraform/internals/json-format)), which a program can read. This step's `plan.json` and `plan-restore.json` are recorded plans in that shape (invented, for the firm's AWS account `000000000000`).

**What the plan says for each resource.** Its `resource_changes` list holds one entry per resource, with its `address`, `type`, `mode` (`managed` for a resource Terraform owns, `data` for a **data source** it only reads) and a `change`. The change's `actions` list is one of `["create"]`, `["update"]`, `["delete"]`, `["read"]`, `["no-op"]` (nothing to do), or one of the two **replace** forms, `["delete", "create"]` and `["create", "delete"]`. HashiCorp writes a replace as two actions "to allow callers to … just scan the list for "delete"" and find every deletion. `kind` turns a list into one word; any other list is an error, not a guess.

**A replace is not an update.** An update changes the object in place: a database with a new tag is the same database, with the same data. A replace destroys the object and creates a new one: for a plain database, a new, empty one. Some settings cannot change in place. Adding `restore_to_point_in_time` to an existing `aws_db_instance` is one: the provider's documentation marks it "Forces new resource" ([aws_db_instance](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/db_instance)). The plan names the settings that force a replace in `replace_paths`, and gives the reason in `action_reason` (`replace_because_cannot_update`). A point-in-time restore is a replace whose new database is not empty: it is rebuilt from backups as they stood at the restore time, so everything written after that time is lost with the old one. Changing the time inside an existing restore block does the same, and the plan names that setting with its place in the block, as `restore_to_point_in_time.0.restore_time`. That is the pilot's afternoon, in `plan-restore.json`. A tool that reads `["delete", "create"]` as "it changes" lets it through.

**The check.** `destroy_problems` refuses any plan that deletes or replaces a resource of a type in `DATABASES`. For a restore (a path in `replace_paths` that starts with `RESTORE`) it says what is lost and what to do instead; for any other replace it says which settings force it, so the person reading it knows what to undo. The check knows only the point-in-time restore: a replace forced by `snapshot_identifier` (a database created from a saved copy, a snapshot) is refused too, but as an ordinary replace, and its message says "empty" although the new database starts from the snapshot. A data source is never destroyed, whatever its type: Terraform only reads it. The firm restores a database the way the provider documents, into a *new* instance, and moves the service across when it is checked.

**Terraform is optional here.** The tests read the recorded plans, so you need nothing installed. To run the commands yourself, install Terraform from [HashiCorp's guide](https://developer.hashicorp.com/terraform/install); `terraform -help` checks it, by listing Terraform's commands. Pointed at a free [LocalStack](https://docs.localstack.cloud/) on your own computer, a plan costs nothing; this course never needs a real cloud account.

## Check questions

```question
id: replace-not-update
prompt: A plan shows ["delete", "create"] for aws_db_instance.intake, and its replace_paths do not name restore_to_point_in_time. What will apply do to the database?
options:
  - Change one setting and keep the data
  - Destroy the database and create a new, empty one
  - Nothing until someone confirms each step
answer: Destroy the database and create a new, empty one
explanation: >-
  Both orders of delete and create mean replace, and a plain replace starts the new database empty, whatever the
  old one held. A restore is the exception: its new database is rebuilt from backups, and still loses what came
  after the restore time.
```

```question
id: why-replace-paths
prompt: Why does destroy_problems name the replace_paths, not only the address?
options:
  - Because Terraform needs them to apply the plan
  - Because they say which setting forces the replace, so the person reading knows what to change back
  - Because every resource has them
answer: Because they say which setting forces the replace, so the person reading knows what to change back
explanation: >-
  A refusal that says why is one a person can act on. For the pilot's restore it says what is lost and to restore
  into a new instance.
```

```question
id: data-source
prompt: The plan lists data.aws_caller_identity.current with the action ["read"]. Why is it left out of changes?
options:
  - Because Terraform only reads a data source; it never creates, changes or destroys it
  - Because data sources are always empty
  - Because reads are counted as updates
answer: Because Terraform only reads a data source; it never creates, changes or destroys it
explanation: >-
  mode "data" means Terraform looks something up. Nothing in the account changes because of it.
```

```question
id: why-plan-first
prompt: In your own words, why does the firm read the plan in CI, before anyone runs terraform apply?
answer: >-
  The plan says exactly what apply will do, and apply does only that. Reading it first means a destroyed database,
  a public address or a region outside the UK is refused while it is still words in a file, not after it exists.
explanation: >-
  The rest of Module 5 reads the same plan for regions, networks, egress and encryption.
```

## Hands-on

`main.py` gives you `KINDS`, `DATABASES`, `RESTORE`, `load` and `demo()`, and two recorded plans: `plan.json`, the week's network change, and `plan-restore.json`, the attempt to restore the database. Write four functions, and read `test_main.py` first:

- `kind(actions)`: one word for a list of actions.
- `changes(plan)`: the managed resources' addresses by kind.
- `variables(plan)`: the variables' values by name.
- `destroy_problems(plan)`: why the plan must not be applied.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/50`): the week's plan passes, and the restore is refused with its reason.

## Recap and next

The plan is read before anything exists, and a replace is called what it is. **Next:** step 5.2 reads the same plan for where each resource keeps its data: every one in the UK, backups and the model included.
