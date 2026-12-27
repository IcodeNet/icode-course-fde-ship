# The pilot's secrets

## Concept

Step 0.1 read the pilot's Dockerfile and found a key baked into the image. That key came from somewhere: the pilot's repository. Before anything is deployed, the firm's security team asks a harder question than "is the image clean?". They ask **which secrets have already been shared**, because a secret that has been committed, pasted or baked into an image has to be treated as known to someone else. This step finds every secret in the pilot's repository without ever repeating one, and says what the firm must change.

The pilot's repository is in `pilot.json`: its six files, path to text. It works: `docker run --env-file .env` starts the service with its key and its database password. And it has shared four secrets in four different ways.

## Theory

**A committed secret is a spent secret.** Deleting a key from a file in a new commit does not remove it: git keeps every earlier version, every clone and fork has a copy, and a public repository is read by automated scanners within minutes. [GitHub's own guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository) says to treat such a secret as compromised and to **rotate** it: change it at the service that issued it (the model provider, the database, AWS), so that the old value stops working. Only then is it worth removing from the file. That is why every finding in this step's review says the same two things, in that order.

**Four ways a pilot shares a secret.**

| Where | What it looks like | Why it happens |
|---|---|---|
| A committed `.env` file | `MODEL_API_KEY=…` in a file called `.env` | It is how the service gets its settings on a laptop, and nobody added `.env` to `.gitignore` |
| A setting written in code or config | `FALLBACK_API_KEY = "…"` in `settings.py` | A quick fix "for now" |
| A password inside a URL | `postgresql://intake:<password>@db.acme-law.example/intake`, with the real password where `<password>` is | A connection URL carries the user name and the password before the host: `scheme://user:password@host` |
| A cloud key in a workflow | `AWS_ACCESS_KEY_ID: AKIA…` in a GitHub Actions file: the key's public half, a sign that a long-lived key exists | The pipeline needed to reach the cloud, and a long-lived key was the fastest way |

An **AWS access key ID** has a shape: [AWS's identifier reference](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_identifiers.html#identifiers-unique-ids) says long-lived keys start `AKIA` and temporary ones `ASIA`, followed by 16 capital letters or digits. The ID is the **public half** of a key, like a user name: on its own it signs nothing, and the secret half (the secret access key) is what must never be shared. It is still a finding, because it shows that a long-lived key exists for the pipeline, and its secret half has very likely been copied to the same places. The fix for this one is different: deactivate the key in AWS and replace it, and Module 2 replaces it with OIDC, so the pipeline proves who it is and gets a key that lasts minutes, with nothing stored. The ID in `pilot.json` is the example from AWS's own documentation, never a real key.

**Not every match is a secret.** A scanner that cries wolf is switched off, so the rules say what is *not* a finding:

- A **placeholder** stands in for a secret: an empty value (`MODEL_API_KEY=`), a value in angle brackets (`<your model API key>`), or a **reference** to a value kept somewhere else, which starts with `${`: `${MODEL_API_KEY}` in Docker Compose, `${{ secrets.MODEL_API_KEY }}` in GitHub Actions. A reference is how a secret store is meant to be used.
- **Code that reads a secret** is not a secret: `os.environ["MODEL_API_KEY"]` names where the value comes from. A value counts only when it is a **literal**: a quoted string, or, outside Python, a single word with no space or brackets. In a Python file an unquoted word is code (`API_KEY = settings.api_key`), so only a quoted value counts there; a typed field with a default, `model_api_key: str = "…"`, is a literal and a finding.
- **An inline comment** is not part of the value: `API_KEY= # set in the secret store` is an empty placeholder with a note.
- **`.env.example`** (or `.env.sample`, or `.env.template`) belongs in the repository. It lists the settings the service needs, with placeholders, so a new engineer knows what to set.
- A **name that is not a secret's**: `TOKEN_ISSUER` holds the address of the identity provider, not a token. As in step 0.1, only the last part of a name after `_` counts.

**A finding never repeats the secret.** The review goes into a ticket, a chat or an email, which is exactly how secrets spread. Each finding says where the secret is and what kind it is, and nothing else. [GitHub secret scanning](https://docs.github.com/en/code-security/secret-scanning/introduction/about-secret-scanning) works the same way, and its [push protection](https://docs.github.com/en/code-security/secret-scanning/introduction/about-push-protection) refuses a push that holds a known kind of key; Module 3 adds the course's own check to CI. The [OWASP Secrets Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html) (OWASP is the Open Worldwide Application Security Project) covers the rest of a secret's life.

**What this scan cannot see.** It reads one line at a time, in the latest files only. It misses a secret split across lines (a private key, a multi-line YAML value), an encoded one (base64), one in a file type it has no rule for, one in git history, and any secret whose setting has an unusual name. That is why the team also runs a dedicated scanner over the whole history, and why rotation, not the scan, is what makes a leaked secret safe.

## Check questions

```question
id: delete-is-not-enough
prompt: An engineer deletes the committed .env file in a new commit and pushes. Is the key safe now?
options:
  - Yes, because the file is gone
  - No, because git history and every clone still hold it; the key has to be changed at the service that issued it
  - Yes, if the repository is private
answer: No, because git history and every clone still hold it; the key has to be changed at the service that issued it
explanation: >-
  A commit does not rewrite the past. Once a secret has been pushed, treat it as known, rotate it at its source so the
  old value stops working, then remove it from the files.
```

```question
id: reference-or-secret
prompt: Which of these lines in a workflow file is a finding?
options:
  - "MODEL_API_KEY: ${{ secrets.MODEL_API_KEY }}"
  - "AWS_ACCESS_KEY_ID: AKIAIOSFODNN7EXAMPLE"
  - "AWS_REGION: eu-west-2"
answer: "AWS_ACCESS_KEY_ID: AKIAIOSFODNN7EXAMPLE"
explanation: >-
  The first is a reference to GitHub's secret store, which is how a workflow should get a secret. The region is not a
  secret. The second is an access key ID written into the file, in AWS's documented shape: the public half of a long-lived key, which shows the key exists and should be deactivated and replaced.
```

```question
id: code-reads-secret
prompt: settings.py has MODEL_API_KEY = os.environ["MODEL_API_KEY"]. Why is that line not a finding?
options:
  - Because Python files are never scanned
  - Because the value is code that reads the secret from the environment, not the secret itself
  - Because the name does not end in KEY
answer: Because the value is code that reads the secret from the environment, not the secret itself
explanation: >-
  The line says where the value comes from. The secret lives in the environment, which the secret store fills in
  Module 3. Its neighbour, FALLBACK_API_KEY = "...", writes a literal value and is a finding.
```

```question
id: why-never-repeat
prompt: In your own words, why does the review say where a secret is but never show it?
answer: >-
  Because the review is shared in tickets, chats and emails, and every copy of a secret is one more place it can leak
  from. The path, the line and the kind of secret are enough to find it and to know what to rotate.
explanation: >-
  A report that repeats the secrets it found spreads them. The same rule holds for logs: Module 3 redacts secrets before
  a log line is written.
```

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), on the gap between a pilot and a service a customer runs.

## Hands-on

`main.py` gives you the rules as regular expressions (`AWS_KEY_ID`, `URL_PASSWORD` and `SETTING`), `unquoted`, which returns the text inside one pair of matching quotes, and `load_pilot`, which reads `pilot.json`. Write three functions, and read `test_main.py` first:

- `is_placeholder(value)` says whether a value stands in for a secret: empty, in angle brackets, or a reference that starts with `${`, with spaces and one pair of quotes taken off first.
- `find_secrets(path, text)` returns every finding in one file: the whole file first when it is a committed `.env` file, then line by line an AWS access key ID, a password inside a URL, and a literal value for a setting whose name ends in KEY, TOKEN, SECRET or PASSWORD.
- `review(files)` turns the findings of every file into the lines the firm's security team reads, by path, and never repeats a secret.

Press **Run tests**. Red at the start is normal.

**Then run it**, in a second terminal in the `course` folder:

```sh
source .venv/bin/activate
cd .workshop/tracks/python/playgrounds/02   # this step's folder: 02 is step 0.2
python main.py
```

The pilot has six findings in three files. The `docker-compose.yml` file and `.env.example` have none: they use references and placeholders.

## Recap and next

You can find the secrets a repository has already shared, tell a secret from a placeholder, a reference or code that reads one, and report each finding without spreading it. **Next:** the Module 0 recap. Then Module 1 builds the container image the firm's IT team accepts, with its settings read from the environment at start-up.
