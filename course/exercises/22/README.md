# Signing in to the cloud with OIDC

## Concept

Step 2.1's pipeline tests, builds and scans, and stops there: to deploy, it has to act in the firm's cloud account. The pilot did that with an AWS access key stored as a GitHub secret: a long-lived password for the cloud, as step 0.2 found, that works from anywhere, for anyone who copies it, until someone remembers to change it. This step removes the key. GitHub vouches for each job with a short-lived token, and the cloud trusts that token only for the jobs the firm names. The work is in deciding, and checking, exactly which jobs those are.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**Federation: trust the identity provider, not a key.** An **identity provider** signs in people or programs and vouches for them to other systems. GitHub Actions is one for its jobs: a job with `permissions: id-token: write` can ask GitHub for an **OIDC token** (OpenID Connect, the standard way to say "who is this" with a signed token). The token is a **JWT** (a JSON Web Token: a header, a set of **claims**, each one fact, and a signature). The cloud checks the signature with GitHub's public keys and swaps the token for short-lived cloud credentials. This trust between two systems with no shared secret is **federation**. GitHub's reference lists the claims ([OIDC reference](https://docs.github.com/en/actions/reference/security/oidc)):

| Claim | What it says | For the firm's production deploy |
|---|---|---|
| `iss` (issuer) | Who signed the token | `https://token.actions.githubusercontent.com` |
| `aud` (audience) | Which system the token is for; by default the repository owner's URL, and set by the action that asks for it | `sts.amazonaws.com` for AWS, `api://AzureADTokenExchange` for Azure |
| `sub` (subject) | Which job is asking | `repo:acme-law/intake:environment:production` |
| `exp`, `iat` | When the token expires, and when it was issued | an expired token is refused |

[Course 3's step 2.2](https://github.com/IcodeNet/icode-course-fde-agents/blob/main/course/exercises/22/README.md) teaches how a server checks a JWT's signature, issuer, audience and expiry; here the cloud does that, and `read_token` (given) plays it. This step is about the part the firm writes: the rule that says which tokens may take which role.

**The subject names the job.** GitHub builds `sub` from where the job runs ([OIDC reference](https://docs.github.com/en/actions/reference/security/oidc)):

- a job with an `environment` (step 2.3): `repo:acme-law/intake:environment:production`;
- otherwise, a branch: `repo:acme-law/intake:ref:refs/heads/main`, a tag: `repo:acme-law/intake:ref:refs/tags/v1.0.0`, or a pull request: `repo:acme-law/intake:pull_request`.

The environment form wins when a job has one, which is why the production deploy job's subject names `production` and not a branch. Names can be reused: if an organisation is deleted and someone else takes its name, their repository has the same name, so GitHub adds the owner's and the repository's numeric ids for repositories created, renamed or transferred after 15 July 2026, `repo:acme-law@<owner id>/intake@<repository id>:ref:refs/heads/main`, and older repositories can opt in. The firm's repository is older and keeps the name form; a policy must match whichever form its repository's tokens carry.

**AWS: a role's trust policy.** In AWS, the pipeline takes an IAM **role** (IAM, Identity and Access Management: a set of permissions that someone may take for a while, by asking AWS's security token service, STS). The role's **trust policy** says who may take it. For GitHub, its statement allows the action `sts:AssumeRoleWithWebIdentity` to the identity provider for GitHub in the account, named by its ARN (Amazon Resource Name, AWS's id for anything): `arn:aws:iam::000000000000:oidc-provider/token.actions.githubusercontent.com`, where `000000000000` is the account id LocalStack plays. Its `Condition` says which tokens ([AWS: a role for GitHub's OIDC provider](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html#idp_oidc_Create_GitHub)):

```json
"Condition": {
  "StringEquals": {
    "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
    "token.actions.githubusercontent.com:sub": "repo:acme-law/intake:environment:production"
  }
}
```

The rules IAM applies ([condition operators](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_elements_condition_operators.html#Conditions_String)): `StringEquals` is an exact match, case counted; `StringLike` lets `*` match any run of characters and `?` exactly one, anywhere in the value, and still matches the value as a whole; a key with a list of values holds when any one of them matches; and every key must hold. A claim the token does not have never matches. A `Deny` statement that applies beats every `Allow` ([explicit and implicit denies](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic_AccessPolicyLanguage_Interplay.html)).

**Too wide is the common mistake.** Every GitHub repository in the world gets tokens from the same issuer, so the trust policy is the only thing between a stranger's workflow and the firm's account. IAM itself refuses to save a policy for GitHub's provider with no `sub` condition, or one whose value is only wildcards; and AWS warns that a `sub` not limited to an organisation or repository lets workflows outside your control take the role. Narrower is still the firm's choice, and its rule for a production role is: the audience is exactly `sts.amazonaws.com`, and every subject is one the role is for, written in full. So `policy_problems` refuses:

- `repo:acme-law/*` with `StringLike`: every repository of the organisation, including one an intern makes tomorrow;
- `repo:acme-law/intake:*`: every branch and every pull request of the right repository, so a pull request could deploy to production;
- a `sub` matched as a prefix, as a hand-written check might do: `repo:acme-law/intake` would then also let in `repo:acme-law/intake-tools`;
- no audience check: a token GitHub made for another system (any `aud`) would work here too.

**Azure: a federated identity credential.** In Microsoft Entra ID (Microsoft's identity provider), an app registration or managed identity holds up to 20 federated identity credentials, each an issuer, a subject and audiences (`api://AzureADTokenExchange`). Each must match the token exactly: wildcards are not supported, and a mismatch is not reported when you create the credential; the exchange simply fails later ([configure an app to trust an external identity provider](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation-create-trust)). That is a **standard** credential, and every subject needs its own one; moving to the numeric-id subjects means adding a credential first ([immutable subjects](https://learn.microsoft.com/en-us/entra/workload-id/workload-identities-github-immutable-subjects)). Entra ID also has **flexible federated identity credentials**, in preview: in place of a subject, an expression such as `claims['sub'] matches 'repo:acme-law/intake:ref:refs/heads/*'`, where `*` and `?` are wildcards, joined with `and` to an exact match on `repository_id` or `repository_owner_id` (the numeric ids of the repository and its owner), which GitHub's expressions must include ([flexible federated identity credentials](https://learn.microsoft.com/en-us/entra/workload-id/workload-identities-flexible-federated-identity-credentials)). So an Azure credential can be made too wide by a wildcard after all, and the rule for AWS applies to it: `repo:acme-law/*` or a `*` over every branch lets in more than the one workflow you meant. `credential_matches` plays the standard form only: exact, with no wildcards.

**What the subject trusts.** `repo:acme-law/intake:environment:production` is not one job: it is every job, in every workflow of the repository, that names `environment: production`. The rollback workflow of step 2.4 is one such job, and so is any new workflow merged to `main`. What narrows it is the environment's own rules (step 2.3: its reviewers and the branches that may deploy). To narrow it to one workflow as well, GitHub lets an organisation or a repository add `job_workflow_ref` to its subject, through its REST API (`include_claim_keys`); for a job that uses a reusable workflow, that claim is the path and ref of the reusable workflow, so a role can require that production is deployed only by one reviewed workflow ([OpenID Connect reference](https://docs.github.com/en/actions/reference/security/oidc)). An Entra ID flexible credential can match `job_workflow_ref` too.

**In the workflow.** The production deploy job asks for its token and takes the role, with no secret in the repository ([GitHub: OIDC in AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)). `eu-west-2` is AWS's London region.

```yaml
deploy-production:
  needs: scan
  environment: production
  permissions:
    contents: read
    id-token: write
  steps:
    - uses: aws-actions/configure-aws-credentials@789683517d297d8e6dae7a179e3ab5483a61a739 # v6.3.3
      with:
        role-to-assume: arn:aws:iam::000000000000:role/acme-law-intake-deploy-production
        aws-region: eu-west-2
```

## Check questions

```question
id: why-no-key
prompt: What does OIDC federation give the firm that a stored AWS access key does not?
options:
  - A faster deployment
  - Short-lived credentials, issued only to the jobs the trust policy names, and no long-lived key in GitHub to copy
  - Access to every AWS account
answer: Short-lived credentials, issued only to the jobs the trust policy names, and no long-lived key in GitHub to copy
explanation: >-
  A stored key works for anyone who has it, from anywhere, until it is changed. Federated credentials expire on their
  own, and only a job whose token's claims the role's conditions accept gets them.
```

```question
id: prefix-sub
prompt: A hand-written check treats sub "repo:acme-law/intake" as a prefix. Which token does it wrongly accept?
options:
  - "repo:acme-law/intake:environment:production"
  - "repo:acme-law/intake-tools:ref:refs/heads/main"
  - "None; a prefix is safe"
answer: "repo:acme-law/intake-tools:ref:refs/heads/main"
explanation: >-
  intake-tools starts with intake. IAM's StringLike and StringEquals match the whole value, so only a pattern that
  says so (with a *) reaches further.
```

```question
id: wide-pattern
prompt: "The pilot's role trusts StringLike sub repo:acme-law/intake:* with the audience checked. What can now deploy to production?"
options:
  - Only jobs that name the repository's production environment
  - Any job in acme-law/intake, on any branch, any tag and any pull request
  - Nothing, because IAM refuses wildcards
answer: Any job in acme-law/intake, on any branch, any tag and any pull request
explanation: >-
  IAM accepts that pattern: it is not only wildcards. The firm's own rule refuses it for a production role, which
  names repo:acme-law/intake:environment:production in full.
```

```question
id: audience-check
prompt: In your own words, why must the role check the audience as well as the subject?
answer: >-
  The audience says which system the token was made for. Without the check, a token GitHub issued to the same job
  for another service would also open the firm's AWS account, and whoever holds that other service's tokens could
  use them here.
explanation: >-
  The same idea as an API key for one service only: a token is accepted by the system it was made for, and no other.
```

## Hands-on

`main.py` gives you `read_token` (a token's signature, issuer and times checked against a key set), `statements`, `as_list`, `applies` and `assume_role`, and the constants `GITHUB_ISSUER`, `KEY_PREFIX`, `PROVIDER_ARN`, `AWS_AUDIENCE`, `AZURE_AUDIENCE` and `PRODUCTION`. `trust-policy.json` is the firm's production role, `trust-policy-pilot.json` the pilot's and `federated-credential.json` the firm's Azure credential. Write five functions, and read `test_main.py` first:

- `string_like(pattern, value)` is IAM's `StringLike`.
- `condition_holds(condition, claims)` decides a statement's `Condition` for a token's claims.
- `trusts(policy, claims)` says whether a trust policy lets the token take the role.
- `policy_problems(policy, subjects)` names what makes a trust policy wider than the subjects it is for.
- `credential_matches(credential, claims)` is Azure's exact match.

The tests make an RSA key (a public-key signing method) of their own, sign GitHub-shaped tokens with it, and hand `read_token` only the public half, as GitHub publishes its keys. Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/22`): the pilot's role says yes to a pull request in another repository, and the firm's says no.

## Recap and next

You can let a pipeline into the firm's cloud with no stored key, write a trust policy that names one repository's production environment in full, and refuse one that a wildcard, a prefix or a missing audience opens to others. **Next:** step 2.3. The production role trusts the job with `environment: production`; that environment now needs someone to approve each deployment, and the image it deploys must be the one that was tested.
