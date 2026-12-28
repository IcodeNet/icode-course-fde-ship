# Recap: what we learned

Module 3 keeps the service's own secrets, the model key and the database password, where the firm controls them: in a store the service signs in to with no key, changed on schedule without a failed request, kept out of every log line and every error, and caught by CI if anyone commits one. This recap goes back over each step: the problem, our approach, and what a team does at work.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), which this module puts into practice for the securing part.

There is no hands-on in this step. `notes.md` is yours to fill in.

## What each step solved

### 3.1 · A secret store, read at start-up

- **The problem.** The secrets sat in environment variables in the deployment, visible in its settings, in `docker inspect` and to every program the service started.
- **Our approach.** Each secret read from Secrets Manager by name, at its `AWSCURRENT` version, with the platform's role and no key; a start-up that refuses with every missing secret, never an empty one; a cache with a time to live that never serves an expired value; and an environment for child processes with no secret and no AWS setting in it.
- **In production?** Yes. The task role's permissions name only these secrets, the team reviews who reads them, and Module 5's Terraform creates the secrets and the role.

### 3.2 · Rotation without downtime

- **The problem.** Changing a key meant revoking the old one first, and every request failed until each copy's cache expired.
- **Our approach.** AWS's four steps: a pending version created once, `AWSCURRENT` moved at the end, both keys valid in between, and the old key revoked only one cache lifetime after the switch and only when nothing else still uses it; a whole rotation played minute by minute with no failed request.
- **In production?** Yes, with the rotation run by Secrets Manager on a schedule, alternating users for the database password, and an alert when a rotation fails (Module 6).

### 3.3 · Nothing secret in a log

- **The problem.** Logs held the database password inside a connection error, and clients' names, emails and phone numbers.
- **Our approach.** A filter on every handler that replaces the service's secrets by value, as written and URL-quoted, and a client's email addresses, UK phone numbers in a normal form and names in any case, in the message, the whole traceback and the stack.
- **In production?** Yes, and the team logs identifiers rather than contents, so the filter is the last line rather than the only one.

### 3.4 · Secret scanning in CI

- **The problem.** A secret added in one commit and deleted in the next left the pull request's files clean and its history not.
- **Our approach.** Step 0.2's scan over every commit of the pull request, each finding once by a fingerprint that does not write the secret down, an allow-list of reviewed test values, and a pre-commit hook that warns earlier.
- **In production?** Yes, often with a dedicated scanner and the code host's own secret scanning as well; the allow-list and the job's files sit under code owners.

## Check questions

```question
id: recap-where
prompt: After Module 3, where does the model key exist while the service runs?
options:
  - In the deployment's environment variables
  - In the secret store, and in the memory of each running copy for at most its cache lifetime; never in the environment, a child process, a log or the repository
  - In a .env file in the image
answer: In the secret store, and in the memory of each running copy for at most its cache lifetime; never in the environment, a child process, a log or the repository
explanation: >-
  Each step closes one place: 3.1 the environment and child processes, 3.2 stale copies, 3.3 the logs, 3.4 the
  repository.
```

```question
id: recap-ttl
prompt: Steps 3.1 and 3.2 share one number. Which, and why does it matter to both?
options:
  - The number of secrets, because each needs a rotation
  - The cache's time to live, because it is how long a copy may serve an old secret, so it is also the least time the old secret must stay valid after a rotation
  - The account id, because moto needs it
answer: The cache's time to live, because it is how long a copy may serve an old secret, so it is also the least time the old secret must stay valid after a rotation
explanation: >-
  A longer cache means fewer reads of the store and a longer wait before the old key can go.
```

```question
id: recap-shared
prompt: In your own words, what does the firm do when a pull request's history holds a real secret, even if a later commit removed it?
answer: >-
  Treat it as shared: change it at the service that issued it, so the copy in every clone stops working, then make
  sure the new one lives only in the store. Removing it from the files, or even from the history, does not take back
  the copies others already have.
explanation: >-
  The same rule as step 0.2: change first, then clean up.
```

## Further reading

- [AWS Secrets Manager: Lambda rotation functions](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotate-secrets_lambda-functions.html) and [rotation strategies](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotation-strategy.html)
- [Client-side caching in Python](https://docs.aws.amazon.com/secretsmanager/latest/userguide/retrieving-secrets_cache-python.html) and [the container credential provider](https://docs.aws.amazon.com/sdkref/latest/guide/feature-container-credentials.html)
- [az keyvault secret](https://learn.microsoft.com/en-us/cli/azure/keyvault/secret), for Azure Key Vault
- Ofcom's "Telephone numbers for use in TV and radio drama programmes" (Ofcom is the UK's communications regulator), for phone numbers that belong to nobody: for example 01632 960000 to 01632 960999
- [githooks](https://git-scm.com/docs/githooks) and [git rev-list](https://git-scm.com/docs/git-rev-list.html)
- [Course 5's step 1.3](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/course/exercises/14/README.md), personal data taken out of eval cases, and [course 5's step 3.4](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/course/exercises/36/README.md), a check run from the base branch

**Next:** Module 4 makes every request prove who is asking: tokens checked against the firm's identity provider, roles and 403, the browser's sign-in, one service calling another, and an audit log nobody can quietly change.
