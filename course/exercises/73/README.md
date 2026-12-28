# Secrets, sign-in and roles

**The goal of this step:** apply Modules 3 and 4 to [the client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant): the model key read from the secret store at start-up, so the service starts with the current key or not at all, and who may read which enquiry decided from the groups in a signed-in person's token, so that intake officers see every new enquiry and a fee-earner only the ones assigned to their team.

## Concept

Step 7.3 puts the image in the firm's account. When it starts, it needs the model key, and once it is running it needs to know who is asking. The brief from step 7.1 is plain about the second: "Intake officers see every new enquiry; a fee-earner sees only enquiries assigned to their team." In the pilot, every signed-in member of staff could open every enquiry, so a solicitor in the property team could read an employment client's account of their dismissal.

## Theory

**The model key.** [Step 3.1](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/30/README.md) reads secrets from AWS Secrets Manager at start-up. `store.json` holds the store's recorded answers, in the shape `GetSecretValue` returns, for the key `acme-law/intake/model-key`. While a rotation is in progress there are two versions (step 3.2): the new one is labelled `AWSCURRENT` and the old one `AWSPREVIOUS`. `model_key` takes the current one. If there is none, or it is empty, the service raises `MissingSecret` and does not start: a service that starts without its key fails on the first enquiry instead, while it looks healthy.

**Who is asking.** [Step 4.1](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/40/README.md) checks the token; this step starts from its claims, in `people.json`. Entra ID, the firm's identity provider, writes the person's security groups into the `groups` claim by object id, the id that never changes (step 4.2). `access` reads two things from them: whether the person is an intake officer, and which practice teams (`TEAMS`: property, employment, private client) they are a fee-earner in. A team counts only for someone who is also in the fee-earners' group, so a member of the team's group who is not a fee-earner, such as a team secretary, reads nothing here. A `groups` claim that is not a list gives nothing at all, never everything.

**Who may read what.** It is the least-privilege idea of [course 3, MCP servers and agent skills for customer systems](https://github.com/IcodeNet/icode-course-fde-agents), applied to people: each person gets the least that their work needs. `can_read` gives an intake officer every enquiry whose status is `new`, and a fee-earner an enquiry assigned to one of their teams. An intake officer does not read an enquiry once it is assigned, and IT, who run the service, read no client's enquiry. The answer for a person who matches neither is no: the default is closed. A refusal is a 403 to the person who asked (step 4.2), and step 7.5 records every view that is allowed.

## Check questions

```question
id: no-key
prompt: The store has the model key only as AWSPREVIOUS, in the middle of a rotation that went wrong. What does the service do at start-up?
options:
  - Starts with the previous key
  - Raises MissingSecret and does not start, because there is no current key
  - Starts and waits for a key
answer: Raises MissingSecret and does not start, because there is no current key
explanation: >-
  The previous key is about to be revoked. A service that cannot start says so at once, where a deploy can see it.
```

```question
id: other-team
prompt: A fee-earner in the property team opens an employment enquiry. What does can_read say?
options:
  - Yes, every fee-earner reads every enquiry
  - No, a fee-earner reads only enquiries assigned to their own team
  - Yes, if the enquiry is new
answer: No, a fee-earner reads only enquiries assigned to their own team
explanation: >-
  The brief limits each fee-earner to their team's enquiries; new ones are for the intake officers.
```

```question
id: closed-default
prompt: In your own words, why does a person with no matching group read nothing, rather than everything?
answer: >-
  A missing or unexpected group is a mistake somewhere, in the token or in the firm's directory. Failing closed means
  the mistake shows as someone who cannot read an enquiry and asks IT, not as client data shown to the wrong person.
explanation: >-
  The same rule as step 4.2's route table: what is not allowed is refused.
```

## Hands-on

`main.py` gives you `MODEL_KEY`, `INTAKE_OFFICERS`, `FEE_EARNERS`, `TEAMS`, `MissingSecret`, `load` and `demo()`, and `store.json`, `people.json` and `enquiries.json`. Write three functions, and read `test_main.py` first:

- `model_key(answers, name)`: the current value of the model key, or no start.
- `access(claims)`: an intake officer or not, and the teams a person is a fee-earner in.
- `can_read(claims, enquiry)`: whether a person may read an enquiry.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/73`): the service starts, and each enquiry has exactly its readers.

## Recap and next

The service starts with its current key, and each person reads only their part of the firm's enquiries. **Next:** step 7.5 records every view, export and change of an enquiry in the audit log.
