# The brief and the data map

**The goal of this step:** start the capstone from what the firm asked for, written as a brief, and a data map of where each piece of personal data in an enquiry goes, each flow checked for a UK region, a purpose and a time it is kept, so that every later step builds a service the firm has already agreed to.

## Concept

Modules 1 to 6 each solve one part of shipping a service into the customer's environment: the image, the pipeline, secrets, sign-in, the network and the bill. Each used its own small example. Module 7 puts them together in one service, the first version of the portfolio project **[the law firm client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant)**. Enquiries arrive at Acme Law as long emails. The model extracts the parties, the matter type, the key dates and the urgency into a form, and lists the names to check for conflicts of interest (a matter the firm cannot take on because it already acts for someone on the other side). The conflict check runs in the firm's own system, and a person decides whether to take the matter on.

Before any code, the capstone answers the question the pilot never did: what personal data does an enquiry hold, and where does each piece go? The pilot sent enquiry text to a model in the United States on the engineer's own key, and client email addresses to an analytics service nobody had listed.

**Read alongside:** the Forward Deployed newsletter's edition 10, "Handover and hiring" (Tuesday 2 February 2027), as further reading beside [course 8, The field engagement capstone](https://github.com/IcodeNet/icode-course-fde-capstone).

## Theory

**The brief.** `brief.json` is what the firm's IT manager wrote down: client data stays in the UK; staff sign in with their Acme Law accounts; intake officers see every new enquiry and a fee-earner (a solicitor whose time is billed) only the ones assigned to their team; a declined enquiry is deleted 30 days after the decision; and every view, export and change is in the audit log. Each requirement becomes a check in a later step: residency in step 7.6, sign-in and roles in step 7.4, the audit log in step 7.5. The brief also lists the **personal data** an enquiry holds: the client's name, email address and phone number, the other parties' names, the enquiry's own text and its key dates.

**The data map.** `data-map.json` has one **flow** for each place a piece of personal data goes: the data, where it goes (`to`, with the Terraform resource that holds it where there is one), the region, the purpose and how long it is kept (`retention`). Enquiry text appears three times: it is stored in the document store; it is sent to the model, which does not keep it; and a prompt that Microsoft's abuse monitoring flags is kept for human review. Microsoft's [data, privacy and security page](https://learn.microsoft.com/azure/foundry/responsible-ai/openai/data-privacy) says prompts and completions "are stored in the Azure geography where the customer's Foundry resource is deployed". The firm's resource is in UK South, so that is the United Kingdom geography, not one region, and the map's region says `United Kingdom`. For a customer "approved for modified abuse monitoring", "the data storage and human review process described above is not performed". That approval has an end date: the same page says that "for models first made available on or after January 15, 2027, Modified Abuse Monitoring will no longer be available", even for a customer already approved. Models made available before that date keep it for customers with an existing approval. So before the firm counts on the opt-out, check the date Microsoft first made the model you deploy available. The names also go to the firm's own conflict-check system, which keeps them under the firm's own policy: the service lists them, and the firm's system checks them. A map that leaves a flow out is worse than no map, because people trust it.

**The checks.** `flow_problems` asks three things of each flow: a region, inside the UK (`UK_REGIONS`, read the way step 5.2 reads Azure's display names, so `UK South` is `uksouth`; it also holds the United Kingdom geography, `unitedkingdom`, for a copy Microsoft keeps by geography); a purpose, because data kept for no stated reason is data the firm cannot justify keeping; and a retention, because step 5.5 deletes declined enquiries and every copy needs the same answer. `data_map_problems` adds one more: every item of personal data in the brief is carried by at least one flow, by its exact name. The check reads what people wrote: it cannot see a flow nobody wrote down. That is why step 7.6 checks the plan against the same regions, and why the firm's IT manager and the engineer write the map together.

## Check questions

```question
id: why-map-first
prompt: Why does the capstone write the data map before any code?
options:
  - Because Terraform needs it
  - Because every later step decides where data goes, and the map is where the firm agrees to it first
  - Because the model reads it
answer: Because every later step decides where data goes, and the map is where the firm agrees to it first
explanation: >-
  The regions, retention and roles in steps 7.4 to 7.6 all come from the brief and the map.
```

```question
id: model-flow
prompt: The model does not store enquiry text. Why is sending it to the model still a flow on the map?
options:
  - It is not; only stored data counts
  - Because the text is processed where the model runs, so that place must be in the UK too
  - Because the model charges per flow
answer: Because the text is processed where the model runs, so that place must be in the UK too
explanation: >-
  Step 5.2 makes the same point about deployment types: data processed abroad has left the UK, even if nothing is kept.
```

```question
id: no-retention
prompt: In your own words, why is a flow with no retention refused?
answer: >-
  Data with no stated time to keep it is kept for ever by default. The firm deletes declined enquiries after 30 days,
  so every copy needs its own answer, or a copy somewhere keeps what the firm promised to delete.
explanation: >-
  Step 5.5 deletes the database's copy; the map makes sure no other copy is forgotten.
```

## Hands-on

`main.py` gives you `UK_REGIONS`, `load`, `region_name` and `demo()`, and `brief.json`, `data-map.json` and `data-map-pilot.json`. Write two functions, and read `test_main.py` first:

- `flow_problems(flow)`: a UK region, a purpose and a retention for one flow.
- `data_map_problems(data_map, brief)`: every item in the brief mapped, and every flow checked.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/70`): the firm's map passes, and the pilot's is refused.

## Recap and next

The firm has agreed what data the service holds and where it goes. **Next:** step 7.2 builds the service's core: the intake form extracted from an enquiry, with every name exactly as the client wrote it.
