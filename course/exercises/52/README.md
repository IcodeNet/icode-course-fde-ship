# Keeping data in the UK

**The goal of this step:** check, from the plan, that every resource keeps the firm's data in the UK, every copy of it included, and that the model processes prompts in the UK, because the firm has promised its clients exactly that and a copy abroad breaks the promise as surely as the original would.

## Concept

Step 5.1 reads what the plan will create. It does not ask *where*. Acme Law's client care letter says that client data is stored and processed in the UK, and [step 0.1](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/01/README.md) named the pilot's model, called "in whichever region was the default", as one of its problems. A region is easy to check on the main database. It is easy to miss on the database's backup copy, on a table's replica, or on the model.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), as further reading on securing.

## Theory

**A region, and the firm's three.** A **region** is a set of a cloud's data centres in one place, and a resource lives in one. The firm uses three: Azure's `uksouth` (London) and `ukwest` (Cardiff), from [Azure's list of regions](https://learn.microsoft.com/en-us/azure/reliability/regions-list), and AWS's `eu-west-2` (London). **Data residency** is the promise of where data is kept and processed.

**Where the plan says it.** An Azure resource has a `location`, which a file may write as `UK South` or `uksouth`; `region_name` reads both as `uksouth`, the programmatic name. An AWS resource has a `region`. From version 6 of the AWS provider, every regional resource takes one, which "Defaults to the Region set in the provider configuration" ([enhanced region support](https://hashicorp.github.io/terraform-provider-aws/enhanced-region-support)), and the plan shows it. A resource the check finds no region for is refused: it is not assumed to be in the UK.

**Copies count.** Three of the firm's resources keep a second copy elsewhere, and the copy is client data too:

- `aws_db_instance_automated_backups_replication` copies a database's automated backups to another region. The provider's page says it "has to be created in the destination region" ([aws_db_instance_automated_backups_replication](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/db_instance_automated_backups_replication)), so its own `region` is where the copies go. The recorded plan sends them to `eu-west-1`, Ireland.
- An `aws_dynamodb_table` lists each **replica**, a full copy of the table that the application can use, by its `region_name` ([aws_dynamodb_table](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/dynamodb_table)). A replica whose region the plan cannot know until apply (Terraform leaves the value out and marks it in `after_unknown`) is refused, not skipped: a copy the check cannot place is not a copy in the UK. Only a table's replicas are read this way: a secret in Secrets Manager (`aws_secretsmanager_secret`) can have replicas too, written with `region`, and the check does not read them, because the firm keeps each secret in one region.
- An `azurerm_storage_account` with geo-redundant storage (`GRS`, `RAGRS`, `GZRS` or `RAGZRS`) keeps a second copy in its region's pair (Azure pairs each such region with another in the same geography, the country or area its data stays in): "GRS asynchronously replicates data from the primary region to the paired region" ([reliability in Azure Blob Storage](https://learn.microsoft.com/en-us/azure/reliability/reliability-storage-blob)). UK South and UK West are each other's pair, so the firm's GRS documents stay in the UK. That is why the region pairs are in `PAIRED`: a pair outside the UK would be found the same way.

**The model.** An Azure OpenAI account (`azurerm_cognitive_account`) has a location, and each model **deployment** in it has a type, its SKU (stock-keeping unit, the product it is billed as). Microsoft's page on [deployment types](https://learn.microsoft.com/en-us/azure/ai-foundry/foundry-models/concepts/deployment-types) says that "For **Global** deployment types, the service can process prompts and responses in any geography where the model is deployed", and for DataZone, anywhere in a zone such as the European Union. Developer, a type for testing fine-tuned models (written `Developer` or `DeveloperTier`), is no better for the firm: the page's table gives its data processing as "Any Azure region", and it "doesn't include data residency guarantees or an SLA" (a service level agreement). Only Standard and Regional Provisioned (`ProvisionedManaged`) process prompts within the Azure geography. Data at rest stays in the account's geography either way; it is the *processing* that moves. So `GlobalStandard` in an account in `uksouth` still sends prompts abroad. That is why `model_problem` accepts only those two, `IN_GEOGRAPHY`, and refuses every other type, including one Microsoft adds later: a list of what is allowed fails safe, where a list of what is refused lets a new type through. The firm uses `Standard`, the Azure geography type, and checks on [Microsoft's model table](https://learn.microsoft.com/en-us/azure/ai-foundry/foundry-models/concepts/models-sold-directly-by-azure) that its model is offered that way in `uksouth` before it plans one. [Course 2](https://github.com/IcodeNet/icode-course-fde-models) covers calling the model; this step only decides where.

**Global services.** Some AWS services have no region: AWS says "their control plane is hosted in a single AWS Region, while their data plane is globally distributed", and names IAM (AWS's users, roles and permissions), Route 53 (DNS, the internet's address book) and CloudFront (its content delivery network) among them ([global services](https://docs.aws.amazon.com/whitepapers/latest/aws-fault-isolation-boundaries/global-services.html)). The check cannot say whether one is acceptable: an IAM role holds permissions, not client data, but a CloudFront distribution in front of the intake page caches what passes through it. So each is named until a person records a decision about it, by its address, in `decisions`.

**What it does not see.** The plan says where resources are, not where the service sends data while it runs. Step 5.4 checks that.

## Check questions

```question
id: backup-copy
prompt: The database is in eu-west-2, and its automated backups are replicated with region = "eu-west-1". Does the firm's data stay in the UK?
options:
  - Yes, because the database itself is in London
  - No, because the backup copies are client data too, kept in Ireland
  - Yes, because backups are encrypted
answer: No, because the backup copies are client data too, kept in Ireland
explanation: >-
  A copy is the data. The replication resource is created in the destination region, so its own region is where the
  copies go.
```

```question
id: grs-pair
prompt: Why does a GRS storage account in uksouth pass the check?
options:
  - Because GRS keeps only one copy
  - Because its second copy goes to the paired region, ukwest, which is in the UK
  - Because storage accounts are never checked
answer: Because its second copy goes to the paired region, ukwest, which is in the UK
explanation: >-
  The check adds the paired region as a second region and checks it like any other.
```

```question
id: global-standard
prompt: The Azure OpenAI account is in uksouth and the deployment is GlobalStandard. Where may prompts be processed?
options:
  - Only in uksouth
  - Anywhere the model is deployed, in any geography
  - Only in the European Union
answer: Anywhere the model is deployed, in any geography
explanation: >-
  The account's location says where data at rest is kept. A Global deployment type lets processing move. The firm
  uses Standard.
```

```question
id: no-region
prompt: In your own words, why is a resource with no region refused, rather than assumed to be in the provider's region?
answer: >-
  A guess is not a check. The resource may take its region from a provider set elsewhere, or have none, and the
  plan should say where data goes before anything is created. Setting the region on the resource makes the plan say
  it.
explanation: >-
  The same rule as everywhere in the course: what the check cannot see, it does not pass.
```

## Hands-on

`main.py` gives you `UK_REGIONS`, `PAIRED`, `GEO_REDUNDANT`, `GLOBAL_TYPES`, `MODEL_DEPLOYMENTS`, `IN_GEOGRAPHY`, `load`, `region_name` and `demo()`, and the recorded `plan.json`. Write three functions, and read `test_main.py` first:

- `resource_regions(after, type_)`: every region a resource keeps data in.
- `model_problem(address, after)`: why a model deployment may process prompts abroad.
- `residency_problems(plan, decisions)`: everything in the plan that keeps or processes data outside the UK.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/52`): the backup copy, the table's replica, the undecided CloudFront distribution and the global model deployment are named.

## Recap and next

Every resource, and every copy, in the UK, and the model processing there too. **Next:** step 5.3 checks who can reach those resources: no public address, no rule open to every address, and the firm's offices and VPN as the only way in.
