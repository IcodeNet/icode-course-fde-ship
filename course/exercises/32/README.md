# Rotation without downtime

## Concept

Step 3.1 keeps the model key in a store, and every copy of the service keeps it for five minutes. Now the key has to change: the firm's policy says every 90 days, and at once if it might have leaked. The pilot's way was to make a new key at the provider, revoke the old one, and paste the new one in: every request between the two moments failed, and the copies that still held the old key in their cache failed for five minutes more. This step changes the key while the service runs, with two keys valid during the change, and revokes the old one only when nothing can still be using it.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**AWS's four steps.** Secrets Manager rotates a secret in four steps, each run by a rotation function ([Lambda rotation functions](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotate-secrets_lambda-functions.html)):

1. **createSecret:** store the new value as a new version with the label `AWSPENDING`. If a pending version is already there, a rotation is in progress, so the step uses it and stores nothing: running it twice must not make a second key. That is why `start_rotation` takes a function that makes the value, not the value: it asks the provider for a key only when no pending version exists, so a retry never leaves a second live key at the provider that nobody knows about.
2. **setSecret:** make the new value work where it is used: here, the provider issues the new key, and both keys are valid.
3. **testSecret:** try the new value (a call to the provider with the new key).
4. **finishSecret:** move the label `AWSCURRENT` to the new version. Secrets Manager then puts `AWSPREVIOUS` on the old one, so the last known good version is kept. AWS asks you not to remove `AWSPENDING` yourself: when a rotation succeeds, it may stay on the current version, and a separate call to remove it can make Secrets Manager think the rotation did not finish.

`start_rotation` is step 1 and `finish_rotation` step 4. In the tests, moto plays the labels, and a small `Provider` class plays the model provider.

**Two keys valid, then one.** Between steps 2 and 4, and for a while after, both keys must work. After step 4, a copy of the service that read the key just before the switch still holds the old one in its cache, for up to its time to live (TTL). So the old key can be revoked at the earliest one TTL after the switch, and `revoke_refusal` refuses before then. After that moment, every copy should be on the new key; if the provider's record still shows the old key in use, something else holds it (a forgotten script, an engineer's laptop), and revoking it would break that thing without warning. So the check also refuses when the old key was used after every cache should have moved: find the user first. Even a long cache must stay below the time the firm accepts for a leaked key to keep working.

**Databases: alternating users.** A database password is rotated in the same four steps, with one more choice. With a **single user**, the password changes in place, and AWS says there is a short time, between the change in the database and the change in the secret, in which the database can deny calls, which a retry covers. With **alternating users**, the rotation keeps two database users and changes the other one's password each time, so after a rotation both users' credentials work and an application that reads the secret mid-rotation still gets a valid set ([rotation strategies](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotation-strategy.html)). For a service that must not fail requests, as the intake service, alternating users is the one that keeps two valid credentials, as this step's key does.

**Played, minute by minute.** The tests play a whole rotation: three copies of the service, each with its own cache read at a different moment, call the provider every 30 seconds. With the steps in this order, no request fails. With the old key revoked at the switch, requests fail until the last cache expires.

## Check questions

```question
id: revoke-first
prompt: The pilot revoked the old key the moment it made the new one. Why did requests fail for several minutes, not just for a moment?
options:
  - Because the provider was slow
  - Because every copy of the service kept the old key in its cache until its time to live ran out, and the provider refused it
  - Because Secrets Manager was down
answer: Because every copy of the service kept the old key in its cache until its time to live ran out, and the provider refused it
explanation: >-
  The switch in the store is instant; the copies move only when their caches expire. The old key has to keep working
  for at least that long.
```

```question
id: idempotent-create
prompt: The rotation function's first step runs twice after a time-out. What should the second run do?
options:
  - Create a second pending version with another new key
  - Find the pending version the first run stored, and use it, without asking the provider for another key
  - Remove the pending version and start again
answer: Find the pending version the first run stored, and use it, without asking the provider for another key
explanation: >-
  A second new key would leave the first one valid at the provider and unknown to everyone. The pending label is how
  the steps find each other's work.
```

```question
id: late-use
prompt: An hour after the switch, the provider shows the old key used ten minutes ago. Every cache lasts five minutes. What does it mean?
options:
  - Nothing; revoke it
  - Something other than the service still uses the old key, so revoking it now would break that thing without warning
  - The rotation failed
answer: Something other than the service still uses the old key, so revoking it now would break that thing without warning
explanation: >-
  The service's copies have all read the store since the switch. Find the user, move it to the store, then revoke.
```

```question
id: alternating
prompt: In your own words, why does alternating users rotation suit the intake service's database password better than single user rotation?
answer: >-
  With alternating users there are two database users, and each rotation changes the other one's password, so both
  sets of credentials work after it and the service never meets a refused password while its caches move. With a single user
  the password changes in place, and there is a short time in which a request can be refused.
explanation: >-
  The same idea as the model key: two valid credentials during the change, then one.
```

## Hands-on

`main.py` gives you `store()`, `stages` (each version's labels), `RotationError`, `Provider` (the model provider, which issues keys, accepts valid ones, and remembers when each was last used), `Instance` (a copy of the service with step 3.1's cache) and `demo()`. Write three functions, and read `test_main.py` first:

- `start_rotation(client, name, make_value)` is createSecret: one pending version, and one new key, however often it runs.
- `finish_rotation(client, name)` is finishSecret: `AWSCURRENT` moves to the pending version.
- `revoke_refusal(switched_at, now, ttl, last_used)` says why the old key may not go yet, or `None`.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/32`): three copies of the service rotate through a whole change with no failed request, and the old key is revoked five minutes after the switch.

## Recap and next

You can rotate a key in AWS's four steps with two valid keys during the change, and revoke the old one only when no cache and no forgotten user can still hold it. **Next:** step 3.3. The keys are in a store and change on schedule; the next leak is the service's own logs.
