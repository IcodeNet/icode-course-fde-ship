# One service calling another

## Concept

Steps 4.1 to 4.3 sign people in. The intake service also calls the firm's **case management system**, where matters and clients are kept, to check each enquiry's names for conflicts of interest. That system checks tokens too, as step 4.1 does. The pilot simply passed on the token of whoever was using the intake page. That works on the first day and is wrong for good: the case management system ends up trusting tokens that were never issued for it, and a person's rights travel wherever the intake service sends them. This step signs the intake service in *as itself*, for that one system.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**The client credentials flow.** When a program acts in its own name, with no person in the loop, it asks the identity provider's token endpoint for a token directly ([Microsoft identity platform: client credentials flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-client-creds-grant-flow)). The form says:

| Field | Value here | Why |
|---|---|---|
| `grant_type` | `client_credentials` | "I am a program, signing in as myself" |
| `client_id` | `acme-law-intake` | The intake service's registration in the firm's Entra ID |
| `scope` | `api://acme-law-cms/.default` | The system it wants to call. In a client credentials request Entra ID needs the system's id followed by `/.default`, which means every application permission the firm's administrators granted the service on it ([the .default scope](https://learn.microsoft.com/en-us/entra/identity-platform/scopes-oidc#the-default-scope)) |
| `client_assertion_type`, `client_assertion` | a JWT bearer assertion | How the service proves who it is |

The proof can be a client secret, a certificate, or a **federated credential**: a signed token the platform gives the running service, as step 2.2's pipeline traded GitHub's token for a cloud role. The firm uses the last, so there is no secret to keep, rotate or leak (Module 3's whole subject), and `token_request` has no place for one.

**One audience per token.** The token that comes back has the case management system as its `aud`, and only that. The document store gets its own token, from its own request. A token for one system is never sent to another: the receiving system checks the audience exactly (step 4.1), and if it did not, a token stolen from the document store would open the case management system too.

**Cached, renewed early.** A token lasts about an hour (`expires_in`, in seconds; some Entra ID replies write it as text, so `service_token` reads it as a number either way, and refuses one that is not a finite number above 0: `inf` would keep a token for ever). Asking for a new one on every call slows every enquiry and loads the provider; keeping one until the very last second sends calls that arrive with an expired token. So the service keeps each token and asks for a new one five minutes (`REFRESH_BEFORE_S`) before it expires. The cache is keyed by audience, so one system's token is never given for another's. A refusal from the token endpoint caches nothing: the next call tries again.

**Never pass a person's token on.** The person's token was issued for the intake service. `cms_headers` builds the headers for the call afresh: the service's own token, and only the two headers that help and prove nothing, `x-request-id` (so the two systems' logs can be joined) and `accept-language`. The person's `Authorization` and `Cookie` stay behind, in whatever case they were written (HTTP header names are not case-sensitive). [Course 3's step 2.2](https://github.com/IcodeNet/icode-course-fde-agents/blob/main/course/exercises/22/README.md) makes the same rule for an MCP server, which the MCP specification forbids to pass a client's token through.

**When the other system must know the person.** Sometimes the case management system must decide by *who* is asking, not only by *which service*: a solicitor behind an ethical wall should not see a conflicted matter even through the intake page. Then the service uses the **on-behalf-of flow**: it trades the person's token at the token endpoint for a new one, issued for the case management system, that still names the person ([on-behalf-of flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-on-behalf-of-flow)). It is still a new token for the other system's audience, never the person's own token sent on.

## Check questions

```question
id: why-not-pass-on
prompt: Why does the intake service not send the person's own token to the case management system?
options:
  - Because it is too long for a header
  - Because the token was issued for the intake service's audience, so the case management system should refuse it, and passing it on would lend the person's rights wherever the service sends it
  - Because tokens expire too quickly
answer: Because the token was issued for the intake service's audience, so the case management system should refuse it, and passing it on would lend the person's rights wherever the service sends it
explanation: >-
  Each system trusts only tokens issued for it. The service signs in as itself, or uses the on-behalf-of flow to get a
  new token for the other system.
```

```question
id: default-scope
prompt: The service asks for scope api://acme-law-cms/.default. What does it get?
options:
  - Every permission on every system
  - A token for the case management system with every application permission the firm's administrators granted the service there
  - A token with no permissions
answer: A token for the case management system with every application permission the firm's administrators granted the service there
explanation: >-
  .default names one system and asks for what was granted on it, no more. The grant itself is the firm's decision,
  made once by an administrator.
```

```question
id: refresh-early
prompt: A cached token expires at 10:00:00. When does the service ask for a new one?
options:
  - At 10:00:00 exactly
  - From 09:55:00, five minutes before, so no call leaves with a token about to lapse
  - Only after a call fails with 401
answer: From 09:55:00, five minutes before, so no call leaves with a token about to lapse
explanation: >-
  A call can take a moment to arrive. Renewing early means the other system never sees a token that has just
  expired.
```

```question
id: no-secret
prompt: In your own words, why does the firm prefer a federated credential (a signed assertion from the platform) to a client secret for the intake service?
answer: >-
  A secret is one more thing to store, rotate and possibly leak, and it works for anyone who copies it. An assertion
  is made by the platform for the running service, lives for minutes, and is never written down.
explanation: >-
  The same reason step 2.2 gives for GitHub's token over a stored cloud key.
```

## Hands-on

`main.py` gives you `CLIENT_ID`, `CMS`, `DOCUMENTS`, `ASSERTION_TYPE`, `REFRESH_BEFORE_S`, `FORWARDED`, `TokenEndpointError`, `TokenCache` and `demo()`. Write three functions, and read `test_main.py` first:

- `token_request(audience, assertion)`: the token endpoint's form.
- `service_token(cache, audience, now)`: the service's own token, cached and renewed early.
- `cms_headers(incoming, token)`: the headers for a call made on behalf of a person's request.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/46`): three calls in an hour, with one new token near the end, and the person's token left behind every time.

## Recap and next

The intake service signs in as itself, with no secret, for one system at a time, and a person's token never leaves it. **Next:** step 4.5. Everyone and everything is now signed in; the last step of the module records who saw and changed each enquiry, in a log nobody can quietly change.
