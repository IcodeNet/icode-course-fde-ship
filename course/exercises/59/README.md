# Recap: what we learned

**The goal of this step:** go back over Module 5 in one place, so that you can explain to the firm's IT team, step by step, how the plan shows that the intake service is private, in the UK and keeps data only as long as it should.

Module 5 decides, before anything is created, who can reach the intake service, what it can reach, and where its data lives: a Terraform plan read as data, every resource and every copy in a UK region, no public address and the firm's offices and VPN as the only way in, three hosts the service may call by name, and every store on the firm's own key with declined enquiries deleted on their UK day. This recap goes back over each step: the problem, our approach, and what a team does at work.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), as further reading on securing.

There is no hands-on in this step. `notes.md` is yours to fill in.

## What each step solved

### 5.1 · Reading a Terraform plan

- **The problem.** The pilot's cloud set-up was made by hand, and one edit to "restore yesterday's data" would have thrown the database away.
- **Our approach.** The plan that `terraform show -json` prints, read into what it creates, updates, replaces and destroys, with a replace (delete and create, in either order) called what it is, and a plan that deletes or replaces a database refused with the settings that force it.
- **In production?** Yes: CI runs `terraform plan` on every pull request, a check like this reads the JSON, and a person approves the plan that `terraform apply` then runs, unchanged. Many teams add a policy tool such as Open Policy Agent for the same kind of rule.

### 5.2 · Keeping data in the UK

- **The problem.** A region is easy to check on the database and easy to miss on its backup copy, a table's replica or the model.
- **Our approach.** Every resource's region or location checked against `uksouth`, `ukwest` and `eu-west-2`, with each copy as a region of its own (replicated backups, replicas, a geo-redundant storage account's pair), a model deployment refused unless its type is one of the two that keep processing in the Azure geography (`Standard` and `ProvisionedManaged`), a resource with no region refused, and each global service named until a person records a decision.
- **In production?** Yes, and on Azure often enforced as well by an Azure Policy that allows only UK locations, and on AWS by a service control policy that denies other regions, so the check and the account agree.

### 5.3 · A private network

- **The problem.** The pilot's database had a public address, and its rules let in every address, IPv6 included, every port from one office and SSH from one engineer's home.
- **Our approach.** No public address or internet gateway; inbound rules only from inside the firm's offices or VPN, by subnet, TCP on port 443 only, with `-1` read as every port and any other protocol (UDP, ICMP, GRE) refused; and the document store blocked from public access and limited by its bucket policy to the firm's VPC endpoint.
- **In production?** Yes, with the same rules in the account's guardrails, and a regular review of the security groups against the plan, so a rule added by hand is found.

### 5.4 · What the service may reach

- **The problem.** A library in the pilot sent usage events to its maker, and its model client could reach any endpoint in any region.
- **Our approach.** An allow-list of three hosts by full name; the firewall's domain list an allow-list, checked by HTTPS server name, with no wildcard; outbound rules on TCP port 443 (HTTPS) only; and the service's own recorded calls checked against the same list, whole names only.
- **In production?** Yes, with the firewall's logs as well as the service's, and an alert on any blocked call, which is how a new dependency that phones home is found.

### 5.5 · Encryption and keeping data only as long as needed

- **The problem.** Nothing was encrypted with a key the firm controlled, and every enquiry was kept for ever.
- **Our approach.** Each store of client data on the firm's own customer managed key, read where each resource type names it; declined enquiries deleted 30 days after the decision, in UK calendar days; the audit log never deleted with them.
- **In production?** Yes: the deletion runs as a scheduled job, writes an audit entry for each deletion, and is itself tested against the policy's dates, and the key's use is watched in CloudTrail.

## Check questions

```question
id: recap-copy
prompt: Which Module 5 step finds a database backup replicated to Ireland, and why does it count?
options:
  - 5.3, because backups are reachable from the internet
  - 5.2, because a copy of client data is client data, so its region must be in the UK too
  - 5.5, because backups are deleted after 30 days
answer: 5.2, because a copy of client data is client data, so its region must be in the UK too
explanation: >-
  The replication resource is created in the destination region, so its own region is where the copies go.
```

```question
id: recap-names
prompt: Steps 5.3 and 5.4 both refuse a rule that is too wide. Which pair is the same mistake?
options:
  - 0.0.0.0/0 in an inbound rule, and .openai.azure.com in the egress allow-list
  - Port 443 inbound, and port 443 outbound
  - A VPC endpoint, and a bucket policy
answer: 0.0.0.0/0 in an inbound rule, and .openai.azure.com in the egress allow-list
explanation: >-
  Both name far more than the firm meant: every address in, and every Azure OpenAI account out.
```

```question
id: recap-before
prompt: In your own words, why does Module 5 check the plan rather than the running cloud account?
answer: >-
  The plan says what will exist before it does, so a public database, a region abroad or a destroyed database is
  refused while it is still a change in a pull request. Checking the account as well finds what was changed by hand,
  but the plan is where the mistake is cheapest to stop.
explanation: >-
  The same idea as the course's other gates: refuse before anything runs, then watch what does.
```

## Further reading

- [Terraform's JSON output format](https://developer.hashicorp.com/terraform/internals/json-format), and [installing Terraform](https://developer.hashicorp.com/terraform/install)
- [Azure regions](https://learn.microsoft.com/en-us/azure/reliability/regions-list), [region pairs](https://learn.microsoft.com/en-us/azure/reliability/regions-paired) and [Azure OpenAI deployment types](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/deployment-types)
- [AWS's global services](https://docs.aws.amazon.com/whitepapers/latest/aws-fault-isolation-boundaries/global-services.html) and [the AWS provider's enhanced region support](https://hashicorp.github.io/terraform-provider-aws/enhanced-region-support)
- [Controlling access from VPC endpoints with bucket policies](https://docs.aws.amazon.com/AmazonS3/latest/userguide/example-bucket-policies-vpc-endpoint.html) and [Network Firewall's domain lists](https://docs.aws.amazon.com/network-firewall/latest/APIReference/API_RulesSourceList.html)
- [AWS KMS keys](https://docs.aws.amazon.com/kms/latest/developerguide/concepts.html) and [ICO: storage limitation](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-protection-principles/a-guide-to-the-data-protection-principles/storage-limitation/)
- [Azure AI Search for Apps and Agents](https://github.com/IcodeNet/senior-ai-engineer-labs), cloud design on Azure in more depth, and [Data pipelines for AI](https://github.com/IcodeNet/icode-course-fde-data), course 6, whose data the same retention rules cover

**Next:** Module 6, coming soon ([course plan](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/docs/course-plan.md)), makes sure the bill and the running of the service are the customer's: an estimate, budgets and alerts as code, tested alert rules, a runbook and a restore drill.
