# Recap: what we learned

Module 4 makes every request to the intake service prove who is asking, and records what they saw: tokens from the firm's own identity provider, checked against keys the service keeps up to date; roles from the firm's groups, with 403 for a person without the right; the browser's sign-in with PKCE, a state bound to the browser and a cookie scripts cannot read; the service signed in as itself to call another system; and an audit log in which a change is found. This recap goes back over each step: the problem, our approach, and what a team does at work.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), which this module puts into practice for the securing part. Edition 7, "Enterprise retrieval", asks who may see what; step 4.2 answers it for people.

There is no hands-on in this step. `notes.md` is yours to fill in.

## What each step solved

### 4.1 · Checking a token

- **The problem.** The service trusted whoever reached it, at most through one shared key that said nothing about who was asking.
- **Our approach.** [Course 3's step 2.2](https://github.com/IcodeNet/icode-course-fde-agents/blob/main/course/exercises/22/README.md) checks of signature, algorithm, issuer, audience and times, with the key found in the provider's JWKS by its `kid`; the key set fetched hourly, again at once for a rotated key but never more than every five minutes, kept as last known good while the provider is down, and never trusted after a day; and a 401 whose `WWW-Authenticate` says how to sign in and never why.
- **In production?** Yes, usually through a library (Microsoft's, or PyJWT's `PyJWKClient`) set to the same rules, with the reasons in the service's own log and an alert when every token starts failing.

### 4.2 · Roles and 403

- **The problem.** Every signed-in person could read every enquiry and accept any matter, and the IT team could read what clients wrote.
- **Our approach.** The firm's groups, by object id, mapped to four roles; each route open to the least set of roles, a route not in the table open to nobody, a missing groups claim meaning no roles, a groups overage refused rather than guessed, and 403 (not 401) for a signed-in person without the role.
- **In production?** Yes, often with app roles assigned in Entra ID instead of groups, and with a check against the matter itself for ethical walls, which the token cannot carry.

### 4.3 · The browser's sign-in

- **The problem.** A person in a browser has a password at the provider, which the service must never see, and every value in the trip back can be stolen or played back.
- **Our approach.** The authorisation code flow with PKCE (S256), a state used once and bound to the browser that started it, a nonce checked in the ID token, the provider's errors shown only as one of the codes the service knows, and only after the state is checked, and a session cookie that is `Secure`, `HttpOnly`, `SameSite=Lax` and `__Host-`.
- **In production?** Yes, through a library such as MSAL or Authlib, with sign-out, refresh tokens and the firm's multi-factor sign-in added.

### 4.4 · One service calling another

- **The problem.** The pilot passed a person's token on to the case management system, which then trusted a token not issued for it.
- **Our approach.** The client credentials flow with a signed assertion from the platform and no secret, one token per audience (`api://acme-law-cms/.default`), kept until five minutes before it expires, and a call that carries only the service's own token and two harmless headers.
- **In production?** Yes; where the other system must know the person, the on-behalf-of flow gets a new token for it that names them.

### 4.5 · An audit log nobody can quietly change

- **The problem.** Ordinary log lines could be edited or deleted unseen, and they held the enquiry's text.
- **Our approach.** One entry per view and change, with who, what, when (in UTC) and the enquiry's number only; each entry holding the hash of the one before, so an edit, a removal or a move is found; and an anchor kept elsewhere, so entries cut from the end are found too.
- **In production?** Yes, with the anchor written to immutable storage on a schedule, the log kept for the firm's retention period, and its own reads recorded.

## Check questions

```question
id: recap-401-403
prompt: "Which answer does each caller get? A: no token. B: a token for the case management system. C: a valid token, without the supervisor role, asking to accept a matter."
options:
  - A 401, B 403, C 403
  - A 401, B 401, C 403
  - A 403, B 401, C 401
answer: A 401, B 401, C 403
explanation: >-
  A token for another audience is not a valid token here (step 4.1), so B must sign in to this service. Only C is
  signed in, and lacks the right (step 4.2).
```

```question
id: recap-audience
prompt: Steps 4.1 and 4.4 rely on the same rule. Which?
options:
  - Every token expires after an hour
  - A system accepts only tokens issued for its own audience, so a token never travels from one system to another
  - A token is always a JWT
answer: A system accepts only tokens issued for its own audience, so a token never travels from one system to another
explanation: >-
  4.1 refuses a token for another audience; 4.4 never sends a person's token to another system, and gets one for
  each system it calls.
```

```question
id: recap-found
prompt: In your own words, what is the difference between stopping a change to the audit log and finding one, and which does step 4.5 do?
answer: >-
  Stopping a change needs storage that refuses writes, such as a locked retention policy. Finding one needs a way to
  tell that something changed. Step 4.5 finds changes, with the chain and the anchor; the anchor itself is kept where
  changes are stopped.
explanation: >-
  The two work together: immutable storage for a small anchor, and a chain that makes the whole log checkable.
```

## Further reading

- [Microsoft identity platform: access tokens](https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens), [signing key rollover](https://learn.microsoft.com/en-us/entra/identity-platform/signing-key-rollover) and [access token claims](https://learn.microsoft.com/en-us/entra/identity-platform/access-token-claims-reference)
- [RFC 6750, bearer tokens](https://www.rfc-editor.org/info/rfc6750/), [RFC 7517, JSON Web Keys](https://www.rfc-editor.org/info/rfc7517/) and [RFC 7636, PKCE](https://www.rfc-editor.org/info/rfc7636/)
- [The authorisation code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow), [the client credentials flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-client-creds-grant-flow) and [the on-behalf-of flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-on-behalf-of-flow)
- [MDN: Set-Cookie](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie)
- [Immutable storage for Azure Blob Storage](https://learn.microsoft.com/en-us/azure/storage/blobs/immutable-storage-overview) and [ICO: data minimisation](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-protection-principles/a-guide-to-the-data-protection-principles/data-minimisation/)
- [Course 3's step 2.2](https://github.com/IcodeNet/icode-course-fde-agents/blob/main/course/exercises/22/README.md), the same token checks for an MCP server

**Next:** Module 5, starting with [step 5.1](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/50/README.md), decides who can reach the service, what it can reach, and where its data lives, before anything is created.
