# Checking a token

## Concept

Module 3 kept the service's own secrets safe. The service still trusts whoever reaches it: at most it checks one shared API key, as [course 1's step 5.2](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/52/README.md) taught. A shared key says nothing about *who* is asking, cannot be taken away from one person, and is the same for every member of staff. Acme Law already signs its staff in with its own **identity provider**, Microsoft Entra ID. This step makes every request to the intake service carry an **access token** from that provider, and checks it, before any enquiry is read.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**What course 3 already taught.** [Course 3's step 2.2](https://github.com/IcodeNet/icode-course-fde-agents/blob/main/course/exercises/22/README.md) checks a JWT (JSON Web Token) access token claim by claim: the signature, an algorithm fixed in advance (never the one the token's header asks for, so `alg: none` and a token "signed" with the public key as a shared secret both fail), the issuer (`iss`), the audience (`aud`), the expiry (`exp`) with a small allowance (**leeway**) for clocks that differ, and the claims that must be there. Read it first: this step uses the same checks, with PyJWT's `jwt.decode`, and does not teach them again. The token also says who the person is in `sub`, its **subject**: a fixed id for that person, which never changes when their name or email does; the service uses it as the caller's name in its logs and in step 4.5's audit log. Here the audience is `api://acme-law-intake`, the intake service's own name in the firm's Entra ID (its *application ID URI*). A token the same provider issued for the firm's case management system (`api://acme-law-cms`) is a real, signed token, and it is refused here.

What course 3 leaves out is where the public key comes from, and what happens when it changes. That is this step.

**Keys by `kid`, from a JWKS.** The identity provider signs tokens with a private key and publishes the public half as a **JWKS** (JSON Web Key Set, [RFC 7517](https://www.rfc-editor.org/info/rfc7517/)): a JSON document with a list of keys, at the `jwks_uri` named in its OpenID Connect discovery document ([OIDC on the Microsoft identity platform](https://learn.microsoft.com/en-us/entra/identity-platform/v2-protocols-oidc)). It publishes more than one key at a time, and a token's header says which one signed it by its **key id**, `kid`. Microsoft says plainly: use the `kid` to pick the key ([access tokens: validate tokens](https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens#validate-tokens)), be ready to use any key in the set, and do not read anything into their order: "Neither the order of the keys in the JSON response nor the order in which they were exposed should be considered meaningful" ([signing key rollover](https://learn.microsoft.com/en-us/entra/identity-platform/signing-key-rollover)). So `find_key` picks the key by its `kid` exactly, and only a key that can sign RS256 tokens: type (`kty`) `RSA`, `use` `sig` if it says, and `alg` `RS256` if it says. A token with no `kid` finds no key, even when a key in the set has none: "the first key" is not an answer.

**Keys rotate.** Entra ID replaces its signing keys on a regular basis, with no fixed or promised time between, "and, in the case of an emergency, could be rolled over immediately" ([signing key rollover](https://learn.microsoft.com/en-us/entra/identity-platform/signing-key-rollover)). A service that copied a key once into its settings starts refusing every member of staff on the day it changes. A service that fetches the key set on every request is slow, and fails whenever the provider is slow. Microsoft's advice for a cache, which `signing_key` follows:

| Rule | Why |
|---|---|
| Fetch the key set at the first request, then again once it is an hour old (`REFRESH_S`) | A key the provider removed stops working within the hour |
| A token names a `kid` the cache lacks: fetch again at once, but **no more often than every 5 minutes** (`MIN_REFRESH_S`) | A new key works on its first token; and anyone can send a token with a made-up `kid`, so without the limit, each one would make the service call the provider |
| A fetch fails: keep the last key set that worked (the given `refresh` does this), and try again after 5 minutes | The firm's staff can still work while the provider is briefly down |
| Never trust a key set more than 24 hours old (`MAX_AGE_S`) | A key removed in an emergency must not live on in a cache |

The cache is a `KeyCache` with a clock passed in, so the tests can move time on by an hour or a day without waiting.

**The 401, and what it says.** A request with no valid token gets **401** (Unauthorized, which in HTTP means "sign in": not allowed is 403, step 4.2). Its `WWW-Authenticate` header says how to sign in, in the form [RFC 6750](https://www.rfc-editor.org/info/rfc6750/) gives bearer tokens (an RFC is a numbered internet standard; a *bearer* token works for whoever holds it, so it is never logged):

- no token at all: `Bearer realm="acme-law-intake"`, with no error code, as RFC 6750 asks when a request brings no credentials: the caller may simply not know it needs to sign in;
- a token that failed: `Bearer realm="acme-law-intake", error="invalid_token"`.

Neither says *why*: "expired" or "wrong audience" helps an attacker probe the service, and the service's own log already holds the reason (`TokenError` names PyJWT's error class, never the token). The body is the same sentence every time. The `Authorization` header's scheme, `Bearer`, is read in any case, as HTTP's authentication schemes are; another scheme, such as `Basic`, is no bearer token at all. This course answers 401 with `invalid_token` to a header that says `Bearer` and holds no single token; RFC 6750 also allows 400 with `invalid_request` there. Course 3's step 2.2 adds a pointer to the server's protected resource metadata ([RFC 9728](https://www.rfc-editor.org/info/rfc9728/)) in the same header, for clients that discover where to sign in; the intake service's only client is the firm's own web page (step 4.3), so it leaves that out.

**What the check does not see.** A valid token says who the caller is, not what they may do: a signed-in receptionist and a signed-in supervisor pass this step alike. Step 4.2 adds roles. A stolen token works until it expires, so tokens stay short-lived, and the cache cannot take one back. In production, Microsoft recommends its own libraries over a hand-written cache ([signing key rollover](https://learn.microsoft.com/en-us/entra/identity-platform/signing-key-rollover)); PyJWT's `PyJWKClient` caches keys too. Writing it once shows what such a library must do.

## Check questions

```question
id: why-kid
prompt: The firm's key set holds two keys. Why does the service pick the key by the token's kid, rather than trying the first one?
options:
  - Because the first key is always the oldest
  - Because the provider publishes several keys at once, in no meaningful order, and the kid says which one signed this token
  - Because PyJWT cannot read the second key
answer: Because the provider publishes several keys at once, in no meaningful order, and the kid says which one signed this token
explanation: >-
  During a rotation, old and new keys are both published. Microsoft says to use the kid to select the key and to treat
  the order of the keys as meaningless.
```

```question
id: unknown-kid-limit
prompt: A token names a kid the cache does not have, and the cache fetched the key set two minutes ago. What does the service do?
options:
  - Fetches the key set again at once
  - Refuses the token without fetching, because the last fetch was less than five minutes ago
  - Accepts the token, since the key is probably new
answer: Refuses the token without fetching, because the last fetch was less than five minutes ago
explanation: >-
  Anyone can make up a kid. Without the limit, every such token would send the service to the identity provider. A
  real new key works within five minutes.
```

```question
id: 401-no-error
prompt: A request arrives with no Authorization header at all. What does the WWW-Authenticate header of the 401 say?
options:
  - Bearer realm="acme-law-intake", error="invalid_token"
  - Bearer realm="acme-law-intake", with no error code
  - Nothing; a 401 needs no header
answer: Bearer realm="acme-law-intake", with no error code
explanation: >-
  RFC 6750 asks for no error code when the request brought no credentials. invalid_token is for a token that came and
  failed.
```

```question
id: why-no-reason
prompt: In your own words, why does the 401 never say whether the token expired or had the wrong audience?
answer: >-
  The reason helps someone probing the service learn which part of a forged or stolen token to change. The caller
  only needs to know to sign in again; the reason goes in the service's own log for the team.
explanation: >-
  The same rule as course 3's: a check that fails says as little as it can to the caller.
```

## Hands-on

`main.py` gives you the constants (`ISSUER`, `AUDIENCE`, `ALGORITHMS`, `LEEWAY_S`, `REQUIRED`, `REALM`, `REFRESH_S`, `MIN_REFRESH_S`, `MAX_AGE_S`), `TokenError`, `KeySetUnavailable`, `KeyCache`, `refresh`, `make_app` (the service, with one route) and `demo()`. Write five functions, and read `test_main.py` first:

- `find_key(keys, kid)`: the signing key the token names, or None.
- `signing_key(cache, kid)`: the key from the cache, fetched again by the rules in the table.
- `check_token(token, cache)`: the claims of a valid token, or `TokenError`.
- `bearer_token(authorization)`: the token in the `Authorization` header, None, or `TokenError`.
- `challenge(error)`: the 401's `WWW-Authenticate` header.

The tests make three RSA keys, publish two of them as the firm's provider does, and sign tokens with them. Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/40`): a request with no token, a good token, a token signed with a key the provider has just added, and a bad token.

## Recap and next

Every request now proves who is asking, with a token from the firm's own identity provider, checked against keys the service keeps up to date by itself. **Next:** step 4.2. A token says who; the next step decides what each person may do, and answers 403 when they may not.
