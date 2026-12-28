# A private network

**The goal of this step:** check, from the plan, that nothing of the intake service can be reached from the internet, and that the firm's offices and its VPN (virtual private network: an encrypted link over the internet into the firm's network, for the offices and for staff working away) are the only way in, because sign-in (Module 4) only protects what someone can reach, and a database with a public address can be attacked without ever touching the sign-in.

## Concept

Step 5.2 puts every resource in the UK. It says nothing about who can reach them. The pilot had a public address on its database, a firewall rule that let in "anyone, on port 443" (and a second one for IPv6 that nobody had noticed), a rule that opened every port to the Leicester office "to make testing easier", and a rule for SSH (a remote login to a server's command line) from one engineer's home. `plan-pilot.json` records it. `plan.json` is what the firm's IT provider asked for.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), as further reading on securing.

## Theory

**A private network.** The service runs in the firm's own network in AWS, a **VPC** (virtual private cloud: address space that is the firm's alone, `10.20.0.0/16` here). A **subnet** is a slice of it. A resource there has only private addresses, which the internet cannot route to, unless something gives it a public one: a setting such as `publicly_accessible` on an `aws_db_instance` ("Bool to control if instance is publicly accessible", in the provider's [aws_db_instance](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/db_instance) page), `map_public_ip_on_launch` on a subnet, an **Elastic IP** (`aws_eip`, a fixed public address), or an **internet gateway** (`aws_internet_gateway`, the VPC's door to the internet). The firm's offices reach the service over a site-to-site VPN into the VPC, so it needs none of these.

**Inbound rules, and every address.** A security group is a firewall around a resource, and `aws_vpc_security_group_ingress_rule` lets one kind of traffic in. Its source is an address range in CIDR form (an address, a slash and how many leading bits are fixed): `198.51.100.0/27` is 32 addresses. The prefix length 0 fixes no bits, so `0.0.0.0/0` is every IPv4 address and `::/0` every IPv6 address. A check that looks only for the text `0.0.0.0/0` misses the second, which is why `ingress_problems` asks the range for its prefix length, through Python's [ipaddress](https://docs.python.org/3/library/ipaddress.html).

**The only way in.** `WAY_IN` holds the firm's two offices and the range its VPN gives a person working away (the office ranges are from the blocks kept for documentation, [RFC 5737](https://www.rfc-editor.org/info/rfc5737/), so they are invented). `way_in` asks whether a rule's source lies *inside* one of them (`subnet_of`): a narrower range is fine, a wider one is not, and an IPv6 range is never inside an IPv4 office. A rule from another security group (`referenced_security_group_id`), like the database's rule that lets in only the service, has no address range and stays inside the network.

**One protocol, one port.** The service answers on 443 (HTTPS) only, and HTTPS runs over **TCP** (Transmission Control Protocol, the connection-based way most internet traffic is sent). A rule names its protocol in `ip_protocol`: `tcp` (or its number, `6`), **UDP** (User Datagram Protocol, single messages with no connection, as DNS lookups use), `icmp` (what `ping` uses) or a number such as `47` (GRE, a way to tunnel one network through another). An `ip_protocol` of `-1` means every protocol: the provider's [rule page](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/vpc_security_group_ingress_rule) says it "translates to all protocols, all port ranges". Only TCP and `-1` have ports worth reading. UDP on 443 is not HTTPS; ICMP's `from_port` and `to_port` hold a message type and code (8 and 0 for a ping), not ports; and GRE has no ports at all. So `ingress_problems` reads the protocol first and names any but TCP and `-1` without reading its ports: by its name (`udp`), as "protocol 47" when it is written as a number, and as "no protocol" when the rule has none. For TCP, a rule opens the ports from `from_port` to `to_port`, both included: port 443 is one port, `440` to `450` is eleven, and `-1` is all 65,536 (0 to 65535), whatever ports it names. `ports` returns the range, and `ingress_problems` names it in words. A TCP rule with no `from_port` or `to_port` is not handled, and `ports` fails on one. AWS requires both for TCP, but a port that is not known until apply, such as one taken from another resource, can still be missing: Terraform's [JSON output format](https://developer.hashicorp.com/terraform/internals/json-format) says "Any unknown values are omitted or set to null", and marks them in `after_unknown`.

**The document store.** Documents are in an S3 bucket (Amazon's object storage). Two things keep it private:

- an **S3 Block Public Access** setting with all four of its switches on (`block_public_acls`, `block_public_policy`, `ignore_public_acls`, `restrict_public_buckets`, from the provider's [aws_s3_bucket_public_access_block](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_public_access_block)), so no setting can make it public later. An ACL in those names is an access control list, an older per-object way to grant access;
- a **bucket policy** that denies every request (`"Action": "s3:*"`, `"Principal": "*"`), on the bucket and every object in it (`arn:aws:s3:::acme-law-documents` and `arn:aws:s3:::acme-law-documents/*`), unless it arrives through the firm's **VPC endpoint** (a private door from the VPC to S3), with `StringNotEquals` on `aws:SourceVpce` and no other condition. That is AWS's own example in [controlling access from VPC endpoints with bucket policies](https://docs.aws.amazon.com/AmazonS3/latest/userguide/example-bucket-policies-vpc-endpoint.html). Conditions in one statement must all hold for it to apply, so a second one, such as `aws:SecureTransport` being false, narrows the Deny to plain HTTP and lets everything else through. AWS's page also warns that it "disables console access to the specified bucket because console requests don't originate from the specified VPC endpoint". So the firm's people reach documents through the service, not through the AWS console.

A bucket the plan creates without a policy for it is refused too.

**On Azure.** The same ideas have other names: a virtual network, network security groups, `public_network_access_enabled = false` and private endpoints. [Azure AI Search for Apps and Agents](https://github.com/IcodeNet/senior-ai-engineer-labs) shows them in more depth.

## Check questions

```question
id: ipv6-every
prompt: A rule's source is ::/0. What does it let in?
options:
  - Nothing, because it is not 0.0.0.0/0
  - Every IPv6 address on the internet
  - Only the firm's own network
answer: Every IPv6 address on the internet
explanation: >-
  A prefix length of 0 fixes no bits, in IPv4 or IPv6. The check asks for the prefix length, not for the text.
```

```question
id: minus-one
prompt: A rule from the Leicester office has ip_protocol "-1", from_port 443 and to_port 443. What does it open?
options:
  - Port 443 only
  - Every port, because -1 means every protocol and so every port
  - Nothing, because the ports are ignored
answer: Every port, because -1 means every protocol and so every port
explanation: >-
  With -1 the ports in the rule do not limit it. Reading only from_port and to_port would call it one port.
```

```question
id: wider-range
prompt: Why is a rule for 198.51.100.0/26 refused, when the Leicester office is 198.51.100.0/27?
options:
  - Because /26 is a smaller range
  - Because /26 is twice as wide, so half of it is not the office
  - Because ranges must be written with /32
answer: Because /26 is twice as wide, so half of it is not the office
explanation: >-
  One bit fewer fixed doubles the range. Only a range inside the office's is the office.
```

```question
id: why-endpoint
prompt: In your own words, why does the document store need a bucket policy as well as Block Public Access?
answer: >-
  Block Public Access stops the bucket being opened to everyone. It does not stop someone with AWS credentials
  reaching it from anywhere. The policy says the only way in is through the firm's own network, so a stolen key used
  from outside is refused too.
explanation: >-
  Two different questions: is it public, and from where may even a signed-in caller reach it.
```

## Hands-on

`main.py` gives you `WAY_IN`, `SERVICE_PORT`, `LAST_PORT`, `PUBLIC_SETTINGS`, `PUBLIC_TYPES`, `BLOCK_SETTINGS`, `VPC_ENDPOINT`, `load`, `in_plan`, `denies_all_but_endpoint` and `demo()`, and two recorded plans, `plan-pilot.json` and `plan.json`. Write four functions, and read `test_main.py` first:

- `ports(rule)`: the ports a rule opens.
- `way_in(cidr)`: which office or the VPN a range lies inside.
- `ingress_problems(plan)`: what the inbound rules let in that they must not.
- `exposure_problems(plan)`: what is reachable from the internet.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/54`): the pilot's network is named line by line, and the firm's is private.

## Recap and next

Nothing has a public address, and the offices and VPN are the only way in, on one port. **Next:** step 5.4 turns round and asks what the service itself may reach.
