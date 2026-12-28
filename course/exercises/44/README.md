# The browser's sign-in

## Concept

Steps 4.1 and 4.2 check a token and the roles in it, but the tests make the tokens. A member of Acme Law's staff opening the intake page in a browser has no token: they have a user name and a password at the firm's identity provider, and the intake service must never see that password. This step signs a person in the way the web does: the browser goes to the firm's own sign-in page, comes back with a one-time **authorisation code**, and the service trades the code for the person's tokens. Every part of that trip can be attacked, and each check here closes one way in.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**OAuth 2.0 and OpenID Connect, in one trip.** **OAuth 2.0** is the standard for getting a token that lets a program act within limits ([RFC 6749](https://www.rfc-editor.org/info/rfc6749/)); **OpenID Connect** (OIDC) adds an **ID token**, which says who the person is ([how OIDC works](https://openid.net/developers/how-connect-works/)). The **authorisation code flow** has four moves ([Microsoft identity platform: authorisation code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow)):

1. The service sends the browser to the provider's authorise address, with its own `client_id`, the `redirect_uri` to come back to, the `scope` (`openid profile`: "tell me who this is"), and three random values: `state`, `nonce` and a `code_challenge`.
2. The person signs in at the provider, which the service never sees.
3. The provider sends the browser back to `redirect_uri?code=…&state=…`.
4. The service sends the code to the provider's token endpoint, server to server, and gets the tokens. The intake page is a server-side (confidential) web app, so it also proves who it is there: Microsoft says a `client_secret` or `client_assertion` is "required for confidential web apps", and the firm uses an assertion, as step 4.4 does. `FakeIdentityProvider` leaves that out to keep this step short; PKCE does not replace it.

**What each random value stops.**

| Value | Kept where | Stops |
|---|---|---|
| `state` | the server, with the id of the browser that started (a short cookie) | A callback the service did not start: **login cross-site request forgery**, where someone starts a sign-in as themselves and sends the callback link to a member of staff, who then works in the attacker's account. Microsoft calls a random state the usual way to prevent it |
| PKCE (proof key for code exchange, [RFC 7636](https://www.rfc-editor.org/info/rfc7636/)): a secret **code verifier**, and its SHA-256 hash, the **code challenge** | the verifier on the server; only the challenge goes in the URL | A stolen code: whoever redeems it must send the verifier, which never left the server. Microsoft recommends PKCE for every kind of application, including a server-side one like this |
| `nonce` | the server | An ID token from another sign-in, played back: the provider copies the nonce into the ID token, and the service checks it |

Each is 32 random bytes from `secrets`, written in base64url with no `=` padding: 43 characters of `A-Z`, `a-z`, `0-9`, `-` and `_`. RFC 7636 asks for a verifier of 43 to 128 such characters, so `pkce_pair` takes 32 to 96 random bytes and refuses fewer or more. The challenge method is `S256`; RFC 7636 also allows `plain` (the verifier itself as the challenge), which a stolen URL would give away, so the service never sends it. Microsoft's page on this flow calls PKCE "recommended for all application types, both public and confidential clients", and a random state the usual way to prevent cross-site request forgery ([authorisation code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow#request-an-authorization-code)).

**Finishing, in order.** `finish_sign_in` takes the pending sign-in out of the store *first*, so a state works once whatever happens next: a callback played again, or one that failed half-way, cannot be retried with the same verifier. Then it checks the browser, the age (10 minutes; Entra ID's codes themselves last about a minute), the provider's `error` if there is one, the code exchange, and the nonce. Anyone can write a callback URL, so the `error` is checked only after the state, and shown only when it is one of the codes the service knows: the seven RFC 6749 defines for this reply (`access_denied`, `invalid_request` and five more, [section 4.1.2.1](https://www.rfc-editor.org/info/rfc6749/)), four of the codes OpenID Connect adds for a sign-in that needs the person (`login_required`, `interaction_required`, `consent_required` and `account_selection_required`, [OpenID Connect Core, section 3.1.2.6](https://openid.net/specs/openid-connect-core-1_0.html)), and Entra ID's `invalid_resource` ([Entra ID's error codes](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow#error-codes-for-authorization-endpoint-errors)). Providers add codes of their own, so a service lists the ones it expects from its provider. Any other text is shown as `unknown`, and the `error_description` never. An error callback uses its state up too. The ID token must carry the nonce: one with none is refused. Every refusal tells the person to sign in again, and none says more.

**The session cookie.** After sign-in, the service gives the browser a session id in a cookie, and keeps the person's claims on the server. The cookie's attributes do the work ([MDN: Set-Cookie](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie)):

- `Secure`: sent over HTTPS only;
- `HttpOnly`: the page's own scripts cannot read it, so a cross-site scripting flaw cannot steal it;
- `SameSite=Lax`: not sent with another site's requests, except when the person follows a link to the intake page with a safe method such as GET; a form that another site posts here arrives without it;
- the `__Host-` prefix in its name: the browser refuses the cookie unless it is `Secure`, has `Path=/` and no `Domain`, so another host under `acme-law.example` cannot set or overwrite it.

`Max-Age` is 8 hours, a working day: the next morning starts with a fresh sign-in.

**What the step does not cover.** Signing out, which ends the session here and at the provider; refresh tokens, which renew access without a new sign-in; and the provider's own checks, such as multi-factor sign-in, which the firm sets in Entra ID. In production, a library (MSAL, Microsoft's, or Authlib) runs this flow, and Microsoft recommends one over raw requests. Knowing each check is how you review the library's settings.

## Check questions

```question
id: why-pkce
prompt: Someone copies an authorisation code from a browser's history. Why can they not redeem it?
options:
  - Because codes are encrypted
  - Because the token endpoint asks for the code verifier, whose hash was the code challenge, and the verifier never left the intake service's server
  - Because the code is tied to the person's IP address
answer: Because the token endpoint asks for the code verifier, whose hash was the code challenge, and the verifier never left the intake service's server
explanation: >-
  PKCE turns a stolen code into a useless one. The challenge in the URL is a hash, and a hash does not give back the
  verifier.
```

```question
id: state-browser
prompt: An attacker starts a sign-in with their own account and sends the callback link to a solicitor. What stops the solicitor working in the attacker's account?
options:
  - Nothing; the code is valid
  - The state's pending sign-in records the browser that started it, and the solicitor's browser is not that one, so the callback is refused
  - The nonce
answer: The state's pending sign-in records the browser that started it, and the solicitor's browser is not that one, so the callback is refused
explanation: >-
  A state that is only checked to exist would pass here. Bound to the browser that started it, it stops login
  cross-site request forgery.
```

```question
id: once
prompt: Why does finish_sign_in take the pending sign-in out of the store before it checks anything else?
options:
  - To save memory
  - So that each state, and its code verifier, is used once, even when a later check fails
  - Because the provider asks it to
answer: So that each state, and its code verifier, is used once, even when a later check fails
explanation: >-
  A state left in the store after a failure could be tried again and again. Taking it out first makes every
  callback a single attempt.
```

```question
id: http-only
prompt: In your own words, what does HttpOnly protect against, and what does it not?
answer: >-
  It stops the page's own scripts, including one injected by a cross-site scripting flaw, from reading the session
  id and sending it elsewhere. It does not stop such a script from making requests in the person's name while the
  page is open, so the page still needs to be free of injection.
explanation: >-
  Each attribute closes one door; none of them makes the page itself safe.
```

## Hands-on

`main.py` gives you the firm's settings (`AUTHORIZE`, `CLIENT_ID`, `REDIRECT_URI`, `SCOPE`, `STATE_TTL_S`, `RANDOM_BYTES`, `SESSION_COOKIE`, `SESSION_S`), `SignInError`, `IdpError`, `b64url`, `Pending`, `FakeIdentityProvider`, `read_id_token` and `demo()`. Write four functions, and read `test_main.py` first:

- `pkce_pair(random)`: the code verifier and its S256 challenge.
- `start_sign_in(pending, now, random)`: the URL to send the browser to, and the browser's id.
- `finish_sign_in(pending, query, browser, idp, now)`: the person's claims, or a `SignInError`.
- `session_cookie(session_id)`: the `Set-Cookie` header for the session.

Press **Run tests**. The first test checks your pair against the example in RFC 7636 itself. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/44`): a whole sign-in, the same callback played again, and a callback from another browser.

## Recap and next

A person signs in at the firm's own page, the service never sees their password, and every value that could be stolen or played back works once, for one browser. **Next:** step 4.4. People are signed in; the next step signs the service itself in, to call the firm's case management system.
