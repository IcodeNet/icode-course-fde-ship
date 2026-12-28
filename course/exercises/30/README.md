# A secret store, read at start-up

## Concept

Step 0.2 found the pilot's secrets in its repository, and Module 2 took the cloud key out of GitHub. The service itself still needs two secrets to run: the model provider's API key and the database password. The pilot put them in environment variables set in its deployment, where anyone who can read the deployment's settings can read them, `docker inspect` shows them (step 1.1 checked an image for exactly that), and every program the service starts inherits them. This step keeps them in a **secret store**, reads them at start-up by name, keeps them for a few minutes, and gives none of them to the programs the service runs.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**A secret store.** A secret store keeps each secret encrypted, decides who may read it, records who did, and keeps its versions. On AWS it is **Secrets Manager**; on Azure, **Key Vault**. Each secret has a **name** (`acme-law/intake/model-api-key`) and **versions**. In Secrets Manager, a version carries **staging labels**: `AWSCURRENT` is the version to use, `AWSPENDING` the one a rotation is preparing, and `AWSPREVIOUS` the one before ([rotation's staging labels](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotate-secrets_lambda-functions.html)). The service asks for `AWSCURRENT` by name, and keeps the version id it got, so a log line can say which version was used without saying what it holds.

**No key to read the keys.** The service signs in to Secrets Manager with no key at all. On ECS (Elastic Container Service), the task runs with a **task role**: ECS sets `AWS_CONTAINER_CREDENTIALS_RELATIVE_URI`, an address inside the platform from which the AWS SDK fetches short-lived credentials for that role ([container credential provider](https://docs.aws.amazon.com/sdkref/latest/guide/feature-container-credentials.html)). The role's permissions name the two secrets and nothing else. Step 2.2 did the same for the pipeline; this is the same idea for the running service. In the tests, moto plays Secrets Manager in memory: `store()` makes a client with boto3 (the AWS SDK for Python) and passes AWS's own documentation example key pair, which moto accepts.

**Read at start-up, refuse with every reason.** `load_secrets` reads every secret the service needs before it serves anyone, as step 1.2's settings check does, and refuses to start with one line per secret it could not read. A missing secret is never an empty string: a service that starts with an empty database password fails later, for the first client, with an error that points nowhere. The lines name the secret and the store's error code (or, when the store cannot be reached or signed in to at all, the name of botocore's error, such as `EndpointConnectionError`), never a value and never the store's message, and no other exception is chained, so nothing more reaches the logs.

**Cached, but not for ever.** Reading the store on every request adds a call to it for each one, so the service keeps each secret for a **time to live** (TTL), here a few minutes, and reads it again after that. AWS's own Python caching library refreshes every hour by default and does not invalidate its cache ([client-side caching](https://docs.aws.amazon.com/secretsmanager/latest/userguide/retrieving-secrets_cache-python.html)), so a cached secret can be older than the store's. Two rules follow. The TTL is part of the rotation's timing (step 3.2): an old secret must keep working for at least one TTL after a new one becomes current. And an expired secret is not served when the store cannot be reached: after a rotation, the old value may already be revoked, and an error that says "could not be read" is easier to act on than a wrong password.

**Nothing secret for a child process.** A process the service starts, such as a tool that turns an uploaded enquiry PDF into text, inherits the service's environment unless the service passes its own: Python's `subprocess` passes the parent's environment when `env` is not given (try it: a child started without `env` prints the parent's `INTAKE_MODEL_API_KEY`). Such a tool reads untrusted files, so it should hold nothing worth stealing. `child_environment` builds the environment to pass: without any setting named like a secret (`…_KEY`, `…_TOKEN`, `…_SECRET`, `…_PASSWORD`, as step 0.2 taught), without the AWS SDK's settings (`AWS_…`, which include where to fetch the task's credentials), and without any value that holds a password in a URL (step 1.5). The secrets read from the store were never in the environment at all. This is a deny-list, and it has gaps: it keeps names it does not recognise as secrets, such as `PGPASSWORD` (one word, so its last part is not `PASSWORD`), `DB_PASS`, `OPENAI_APIKEY`, `IDENTITY_…` and `AZURE_FEDERATED_TOKEN_FILE`, and `GOOGLE_APPLICATION_CREDENTIALS`, which points at a key file. In production, pass an allow-list instead (only `PATH`, `LANG` and the few settings the tool needs), and run the tool as another user or in its own container: on Linux, a process running as the same user can often read its parent's environment from `/proc/<parent's process id>/environ` whatever environment it was given.

**On Azure.** Key Vault plays the same part. This course plays only AWS in its tests. On the command line, `az keyvault secret show --vault-name acme-law-intake --name model-api-key` reads the latest version of a secret, and `--version` asks for one in particular ([az keyvault secret](https://learn.microsoft.com/en-us/cli/azure/keyvault/secret)). A deleted secret stays recoverable for a retention period you set, 90 days by default; once soft delete or purge protection is turned on, it cannot be turned off ([Key Vault recovery](https://learn.microsoft.com/en-us/azure/key-vault/general/key-vault-recovery)). For rotation without downtime, Microsoft's advice is the same as step 3.2's: a resource with two sets of credentials ([rotation with two sets of credentials](https://learn.microsoft.com/azure/key-vault/secrets/tutorial-rotation-dual)).

## Check questions

```question
id: why-store
prompt: The pilot's model key is an environment variable in the deployment. What does a secret store add?
options:
  - Nothing; an environment variable is just as safe
  - Encryption, a permission for each reader, a record of every read, and versions that can be rotated, with no copy in the deployment's settings or in docker inspect
  - Faster start-up
answer: Encryption, a permission for each reader, a record of every read, and versions that can be rotated, with no copy in the deployment's settings or in docker inspect
explanation: >-
  An environment variable is visible wherever the deployment's settings are, and to every child process. The store
  decides who reads the secret, and says who did.
```

```question
id: empty-not-missing
prompt: The database password is missing from the store. What should the service do at start-up?
options:
  - Start with an empty password and log a warning
  - Refuse to start, naming every secret it could not read
  - Start and read it later
answer: Refuse to start, naming every secret it could not read
explanation: >-
  An empty password fails for the first client, far from the cause. A refusal at start-up says what is missing,
  before anyone is served.
```

```question
id: ttl-stale
prompt: The service caches the model key for five minutes. The key is changed in the store. When does the service use the new one?
options:
  - At once
  - At most five minutes later, when its cached copy expires and it reads the store again
  - Only after a restart
answer: At most five minutes later, when its cached copy expires and it reads the store again
explanation: >-
  That is why a rotation keeps the old key working for at least one time to live after the switch (step 3.2).
```

```question
id: child-env
prompt: In your own words, why does the PDF tool get an environment without the AWS settings, when it holds no secret value?
answer: >-
  AWS_CONTAINER_CREDENTIALS_RELATIVE_URI tells a program where to fetch the task role's credentials, and the role can
  read the firm's secrets. A tool that reads untrusted files should not be told where the keys are.
explanation: >-
  A setting can lead to a secret without being one.
```

## Hands-on

`main.py` gives you `Secret` (a secret with its version, shown as `**********` when printed), `SecretMissing`, `StartupError`, `store()`, the constants `NAMES`, `SECRET_WORDS`, `AWS_SETTINGS` and `URL_PASSWORD`, and `demo()`. Write four functions, and read `test_main.py` first:

- `fetch(client, name, now)` reads the current version of one secret, or raises a clear `SecretMissing`.
- `cached(cache, client, name, now, ttl)` serves a secret from the cache while it is young, and reads it again when it is not.
- `load_secrets(client, names, now)` reads every secret at start-up, or refuses with every reason.
- `child_environment(environ)` is the environment a child process gets.

The tests start moto's in-memory AWS for each test, with the account id `000000000000` (the one LocalStack plays). Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/30`): start-up refuses while a secret is missing, then reads both, and the PDF tool gets only `LANG` and `PATH`.

**If you have Docker (optional).** [LocalStack](https://docs.localstack.cloud/) plays Secrets Manager on your computer, at `http://localhost:4566` (LocalStack's single port for every AWS service it plays): pass `endpoint_url="http://localhost:4566"` to `boto3.client` in `store()` and create the two secrets with the AWS command line. No test needs it.

## Recap and next

The service reads its secrets by name from a store it signs in to with no key, refuses to start without them, keeps each for a short time and never hands them on. **Next:** step 3.2. A secret in a store can be changed; the next step changes one while the service runs, without a single failed request.
