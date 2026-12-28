# What the service may reach

**The goal of this step:** limit what the intake service can send data *to*, by name, and check both the plan and the service's own calls against that list, because a service that can reach any host can send client data anywhere, whether a library does it, a bug or someone who has broken in.

## Concept

Step 5.3 decides who can reach the service. The other direction matters as much. The pilot's image held an analytics library that sent "anonymous usage events" to its maker's servers, and its model client could call any model endpoint it was given, in any region. Nobody had decided either. Step 5.2 keeps the firm's resources in the UK; this step keeps the service's *traffic* to the three hosts it needs.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), as further reading on securing.

## Theory

**An egress allow-list.** **Egress** is traffic leaving the network. An **allow-list** names what may pass, and nothing else does. The firm's list, `ALLOW`, has three hosts, by their full names: the database (`db.acme-law.example`, on the firm's network), the secret store (`secretsmanager.eu-west-2.amazonaws.com`, AWS Secrets Manager's endpoint in London, from Module 3), and the model (`acme-law-uksouth.openai.azure.com`: Microsoft writes an Azure OpenAI endpoint as `https://YOUR-RESOURCE-NAME.openai.azure.com`, in [the managed identity guide](https://learn.microsoft.com/en-us/azure/foundry-classic/openai/how-to/managed-identity), and the firm's resource name is invented). [Course 2](https://github.com/IcodeNet/icode-course-fde-models) is where the service learns to call a model; this step decides which one it may reach.

**By name, not by address.** A security group can only name address ranges, and the addresses behind a cloud service's name change. So the firm uses two layers:

- its outbound security group rules open only TCP on port 443, HTTPS, to any address. **TCP** (Transmission Control Protocol) is the connection-based way most internet traffic is sent, and HTTPS uses it; **UDP** (User Datagram Protocol) sends single messages with no connection, and is used by DNS lookups and some newer protocols. `egress_problems` refuses any other port, `-1`, every protocol, and any other protocol, such as UDP, even on 443. The database is reached by a rule to its security group on PostgreSQL's port 5432, which has no address range and is not checked here;
- an AWS Network Firewall rule group with a **domain list** then decides by name. Its type must be `ALLOWLIST`, one of `ALLOWLIST`, `DENYLIST`, `REJECTLIST` and `ALERTLIST`. A deny-list names what is stopped, so everything it does not name gets through. Its `target_types` must include `TLS_SNI`, which matches "the Server Name Indication (SNI) of HTTPS traffic", the name a client sends at the start of a **TLS** (Transport Layer Security, the encryption that turns HTTP into HTTPS) connection, and must not include `HTTP_HOST`, which matches plain HTTP's `Host` header ([RulesSourceList](https://docs.aws.amazon.com/network-firewall/latest/APIReference/API_RulesSourceList.html)): the service sends HTTPS only, so allowing the hosts over plain HTTP opens a way out it never uses.

**No wildcards.** In a domain list, `abc.example.com` "matches only the domain `abc.example.com`", while a name with "an initial '.'", such as `.example.com`, "matches `example.com` and matches all subdomains of `example.com`" (the same page). So `.openai.azure.com` allows every Azure OpenAI account in the world, anyone's, in any region: data could leave for an account the firm does not own. `allow_list_problems` refuses a leading dot and a `*`, and any name not in `ALLOW`.

**The service's own calls.** The plan says what the network will allow. The service's log says what it actually tried. `calls.json` is one day of the service's outbound URLs, recorded without their bodies. `call_problems` checks each URL against the same list: HTTPS only, and the host compared **whole**. A check that asks whether a host *ends with* an allowed one lets in `evil-acme-law-uksouth.openai.azure.com`, and one that asks whether it *starts with* one lets in `acme-law-uksouth.openai.azure.com.attacker.example`. `host_of` reads a name the way DNS compares names: case does not matter, and a final dot (the root of DNS, usually left out) changes nothing.

**When something new is needed.** A fourth host is a decision: add it to `ALLOW`, with what it is and why, in a reviewed change, and the plan and the check follow.

## Check questions

```question
id: leading-dot
prompt: The firewall's domain list holds .openai.azure.com. What can the service reach?
options:
  - Only the firm's Azure OpenAI account
  - Every name under openai.azure.com, so anyone's Azure OpenAI account, in any region
  - Nothing, because a leading dot is not valid
answer: Every name under openai.azure.com, so anyone's Azure OpenAI account, in any region
explanation: >-
  A leading dot is the domain list's wildcard. The firm names its one account in full.
```

```question
id: ends-with
prompt: Why does call_problems compare the whole host, not whether it ends with an allowed name?
options:
  - Because it is faster
  - Because evil-acme-law-uksouth.openai.azure.com ends with the same letters and is someone else's host
  - Because hosts are always written in capitals
answer: Because evil-acme-law-uksouth.openai.azure.com ends with the same letters and is someone else's host
explanation: >-
  Text that ends the same way is not the same name. Only an exact match is the firm's host.
```

```question
id: deny-list
prompt: The rule group's generated_rules_type is DENYLIST, with the three hosts as targets. What happens?
options:
  - Only the three hosts can be reached
  - The three hosts are blocked, and every other host gets through
  - Nothing can be reached
answer: The three hosts are blocked, and every other host gets through
explanation: >-
  A deny-list stops what it names. The firm needs the opposite: an allow-list.
```

```question
id: two-places
prompt: In your own words, why check the service's recorded calls as well as the plan's firewall?
answer: >-
  The plan says what the network will allow; the log says what the service really tried. A call the firewall blocks
  is a bug or a library doing something nobody decided, and it shows up in the log before anyone sees it in a
  failed request.
explanation: >-
  The same list checked in two places, so neither can drift from the other unseen.
```

## Hands-on

`main.py` gives you `ALLOW`, `HTTPS_PORT`, `load`, `host_of`, `in_plan`, `domain_list` and `demo()`, and the recorded `plan.json` and `calls.json`. Write three functions, and read `test_main.py` first:

- `allow_list_problems(plan)`: what the firewall allows beyond the list.
- `egress_problems(plan)`: what the outbound rules open beyond HTTPS.
- `call_problems(calls)`: what the service called beyond the list.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/56`): the plan allows only the three hosts, and the day's calls show the pilot's telemetry library and one call without TLS.

## Recap and next

The service reaches three hosts, by name, checked in the plan and in its own calls. **Next:** step 5.5 protects the data where it rests: encrypted with the firm's own key, and kept no longer than the firm's policy allows.
