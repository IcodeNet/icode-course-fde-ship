# Settings checked at start-up

## Concept

Step 1.1 built one image for every environment: the same `acme-law/intake:1.0.0` runs on a laptop, in staging and in production. What differs is its settings: the database, the model's address, the region, which websites may call it. The pilot read them with `os.getenv` wherever it needed one, so a missing database address showed up as an error on the first enquiry, and a production copy ran happily in a US region with debug logs on. This step makes the service read every setting once, at start-up, and refuse to start, with every reason in words the IT team can act on, when one is missing, wrong, or against the firm's rules for that environment.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**One place for settings.** [Course 1's step 2.3](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/24/README.md) taught reading settings and secrets from the environment with [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/), and this step builds on it rather than teaching it again. `Settings` reads each field from an environment variable named with the prefix `INTAKE_`, such as `INTAKE_DATABASE_URL`; a field without a default is required, and `SecretStr` keeps a secret out of `repr` and logs. Keeping configuration in the environment, not in the image, is the third rule of [the twelve-factor app](https://12factor.net/config), and it is why one image can serve every environment.

**Fail fast, all at once.** A container that starts with a bad setting looks healthy until a client sends an enquiry. A container that refuses to start fails its deployment at once, and the platform keeps the old version running. Two kinds of problem stop it:

- the settings do not validate: a variable is missing, or its value has the wrong type or is not one of the allowed values. Pydantic reports every one of them together, as a `ValidationError`.
- the settings validate, and break the firm's rules for the environment: staging or production outside a UK region, any website (`*`) allowed to call the service, debug logs, the model called over plain http.

Either way, the service lists every problem of that kind in one message, so the IT team fixes them in one go, not one restart at a time.

**Name the variable, never a secret.** The IT team sets `INTAKE_DATABASE_URL`, not `database_url`, so each line names the variable. And a line never holds a secret or a value that pydantic rejected: a rejected value is often a secret pasted into the wrong variable, and a start-up message goes into the platform's logs, which many people can read. Two things keep it out. `hide_input_in_errors=True` in the settings' config makes pydantic's own errors leave out the value; and the service raises its `StartupError` `from None`, because an uncaught exception is printed with every exception it was raised from, and pydantic's error would be printed with it. The firm's rules follow the same rule: a refused region or origin is not repeated either, because it may be the same pasted secret. The line names the variable and what is allowed (`allowed: eu-west-2, uksouth, ukwest`), or the place of a value in a list (`origin 2`).

**Rules per environment.** Development, on a laptop with invented data, may use any region, any origin, debug logs and a local model over http. Staging holds copies of real configuration, so it must be in the UK and call the model over https. Production adds the rest: no `*` origin, every origin on https, and no debug logs, which write requests, and so client data, in full. `uksouth` and `ukwest` are Azure's UK regions (London and Cardiff), `eu-west-2` is AWS's London region; Module 5 checks the infrastructure against the same list. UK regions only is Acme Law's own requirement, written in its data protection policy: an example of what a customer asks for. UK GDPR itself allows personal data to go abroad: to a country the UK has found adequate (by adequacy regulations, which cover the EEA, for example), or elsewhere with safeguards such as the ICO's International Data Transfer Agreement, after a transfer risk assessment ([ICO: complying with the transfer rules](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/international-transfers/a-guide-to-international-transfers/how-do-we-comply-with-the-transfer-rules-if-were-initiating-the-restricted-transfer)). So another customer's rule may differ, and the rule lives in their settings check, not in the law.

**Lists are JSON.** pydantic-settings reads a list from one variable written as JSON: `INTAKE_ALLOWED_ORIGINS='["https://intake.acme-law.example"]'`. Text that is not JSON raises its `SettingsError` before any field is checked, and the service turns that into a line that says how to write it.

## Check questions

```question
id: fail-at-start
prompt: Why refuse to start, rather than start and report the bad setting on the first request?
options:
  - Because starting is slow
  - Because a deployment that fails at once leaves the old version running, while a service that starts with a bad setting fails clients later
  - Because pydantic cannot validate settings later
answer: Because a deployment that fails at once leaves the old version running, while a service that starts with a bad setting fails clients later
explanation: >-
  The platform sees a container that will not start and stops the roll-out. A container that starts and then fails
  every enquiry is a broken release in front of clients.
```

```question
id: no-value-in-error
prompt: INTAKE_MODEL_HOST is set to the model's API key by mistake. What should the start-up message say?
options:
  - The variable and the reason (INTAKE_MODEL_HOST is not a valid URL), and nothing about the value
  - The value, so the IT team can see what was set
  - Nothing, so the key stays safe
answer: The variable and the reason (INTAKE_MODEL_HOST is not a valid URL), and nothing about the value
explanation: >-
  The variable and the reason are enough to fix it. The value would put the key into the platform's logs, where it
  would have to be rotated.
```

```question
id: why-staging-uk
prompt: Why does staging have to be in a UK region too, when it never serves real clients?
answer: >-
  Because staging is where real configuration, and often copies of real data, are tried before production. If it
  runs outside the UK, the firm's data can leave the UK before anyone notices, and the deployment that reaches
  production has never been tried where production runs.
explanation: >-
  The firm's rule is about where its data goes, not which copy of the service is called production. Development on a
  laptop with invented data is the only exception.
```

```question
id: all-at-once
prompt: Three settings are wrong. Why report all three, not the first?
options:
  - Because pydantic cannot stop at the first
  - So the IT team fixes them in one change and one deployment, not three
  - Because the first one is never the important one
answer: So the IT team fixes them in one change and one deployment, not three
explanation: >-
  Each failed start costs a deployment. A list of every problem of one kind turns three attempts into one.
```

## Hands-on

`main.py` gives you `Settings`, `StartupError` (its `lines` say why the service refuses to start), `read_settings`, which reads settings from a mapping as if it were the whole environment, and `PILOT_ENVIRONMENT`, what the pilot ran with. Write three functions, and read `test_main.py` first:

- `setting_errors(error)` turns a `ValidationError` into one line per problem, naming the variable and never the value.
- `rule_problems(settings)` lists the firm's rules that the settings break, by environment, in the order of its docstring.
- `startup(environ)` returns the settings, or raises `StartupError` with every reason: a list that is not JSON, the validation errors, or the broken rules.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/12`): the pilot's environment is refused. Add `INTAKE_DATABASE_URL` to `PILOT_ENVIRONMENT` and run it again to see the rules it breaks.

## Recap and next

You can read every setting once, at start-up, check it against the firm's rules for each environment, and refuse to start with a message that names each variable and never its value. **Next:** step 1.3. A service that starts must also tell the platform whether it is alive and ready, and stop without dropping the work it is doing.
