# Roles and 403

## Concept

Step 4.1 makes every request prove who is asking. It does not say what they may do: a receptionist on the intake team, a solicitor, a supervising partner and someone from IT all pass it alike, and the pilot let every signed-in person read every enquiry and accept any matter. A law firm cannot work that way: whether to take a matter on is a supervising partner's decision, and the IT team runs the service without reading what clients wrote. This step gives each person **roles** from the groups the firm already keeps, opens each route to the least set of roles that needs it, and answers **403** to a signed-in person without the role.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**401 or 403.** The two answers mean different things, and a client acts differently on each:

| Status | Meaning | What the caller should do |
|---|---|---|
| 401 Unauthorized | "Sign in": no valid token (step 4.1) | Sign in and try again; the reply has a `WWW-Authenticate` header that says how |
| 403 Forbidden | "Not allowed": signed in, without the right | Nothing: signing in again will not help, so the reply has no `WWW-Authenticate` |

A service that answers 401 to a solicitor who asks to accept a matter sends the browser round the sign-in loop for ever. RFC 6750 does define a header for this case, `error="insufficient_scope"` with a 403, naming the scope a client should ask for ([RFC 6750](https://www.rfc-editor.org/info/rfc6750/)). It fits a program that can ask for a token with more scope. A person's roles come from the firm's groups, and no new token gives them more, so the intake service leaves it out.

**Groups, from the firm's directory.** Acme Law keeps its staff in security groups in Entra ID: the intake team, solicitors and paralegals, supervising partners, and the IT team. Entra ID can put the groups a person is in into the token's `groups` claim, as each group's **object id** (a fixed id such as `3c1e7a52-…`; a group's display name can be changed, its object id cannot) ([access token claims reference](https://learn.microsoft.com/en-us/entra/identity-platform/access-token-claims-reference#payload-claims)). `GROUP_ROLES` maps the four ids to the service's four roles; a group it does not know gives no role. Microsoft prefers **app roles** (roles defined on the application and assigned in Entra ID, which arrive in a `roles` claim) for an application's own rights ([role-based access control for developers](https://learn.microsoft.com/en-us/entra/identity-platform/custom-rbac-for-developers#choose-an-approach)); the firm's IT team already manages groups, so this step maps them; the same mapping works for app roles, read from the `roles` claim instead of `groups`.

**The overage.** When a person is in more groups than fit in a token (200 for a JWT), Entra ID leaves `groups` out and puts in `_claim_names` with a `groups` entry instead, telling the service to ask Microsoft Graph for the full list ([groups overage](https://learn.microsoft.com/en-us/entra/identity-platform/access-token-claims-reference#payload-claims)). A service that reads "no `groups`" as "no groups" refuses a partner for no visible reason; one that reads it as "every group" is far worse. `roles` raises `GroupsOverage`, and the person gets a 403 that says what to do. In production, the firm either assigns the intake service only the groups it uses (Entra ID can then put only those in the token) or the service asks Graph; both are beyond this step.

**The least set, and nothing by default.** Each route in `ROUTES` lists the roles that need it, and no more:

| Route | Roles | Why |
|---|---|---|
| `POST /enquiries` | intake officer | The intake team takes enquiries in |
| `GET /enquiries/{number}` | intake officer, fee-earner, supervisor | Those who work on enquiries read them |
| `POST /enquiries/{number}/decision` | supervisor | Taking a matter on is a partner's decision |
| `GET /audit` | supervisor | The audit log (step 4.5) is read by those accountable |
| `GET /admin/status` | IT admin | IT runs the service, and reads no client's words |

This is [course 3's](https://github.com/IcodeNet/icode-course-fde-agents) least privilege, for people instead of programs. Two rules keep a mistake from opening a door. A route that is not in the table is open to **nobody** (`GET /admin/users` in `make_app` is such a route, until someone decides who needs it). And a route listed with an empty set is a mistake in the table, not a public route: `allowed` refuses it, and `table_problems` names it before it ships, with any role no group gives (a typing mistake such as `admin`) and any route that would let IT read client data.

**What the check does not see.** Roles decide *which kind* of record a person may open, not *which* records: a fee-earner may read any enquiry here, while a firm may limit each to the matters they work on, or keep a conflicted solicitor out of one (**an ethical wall**). That needs data the token does not hold, and is checked in the route against the matter itself. A role also changes only when a new token is issued, so a person removed from a group keeps the role until their token expires; short-lived tokens keep that window small.

## Check questions

```question
id: 401-or-403
prompt: A fee-earner, signed in with a valid token, asks to accept a matter, which only a supervisor may do. What does the service answer?
options:
  - 401, so the browser signs them in again
  - 403, because they are signed in and lack the role, and signing in again will not help
  - 404, to hide that the route exists
answer: 403, because they are signed in and lack the role, and signing in again will not help
explanation: >-
  401 means no valid sign-in; 403 means signed in and not allowed. A 401 here would send the browser round the sign-in
  loop.
```

```question
id: missing-groups
prompt: A token has no groups claim at all. Which roles does the caller get?
options:
  - Every role, because nothing restricts them
  - None
  - The intake officer role, as a default
answer: None
explanation: >-
  A missing fact is never a grant. With no groups, the caller gets no role, and every route answers 403.
```

```question
id: overage
prompt: A partner in 250 groups gets a 403 that mentions too many groups. Why does the service not just read the missing groups claim as no groups?
options:
  - Because it would be slower
  - Because Entra ID left the groups out on purpose and said so in _claim_names; reading that as no groups, or as all groups, would be a guess
  - Because a partner always has every role
answer: Because Entra ID left the groups out on purpose and said so in _claim_names; reading that as no groups, or as all groups, would be a guess
explanation: >-
  The overage claim tells the service to ask Microsoft Graph. Until it does, the honest answer is a 403 that says what
  to fix.
```

```question
id: it-admin
prompt: In your own words, why may the IT admin role check the service's status but not read an enquiry?
answer: >-
  IT runs the service and needs to know it is healthy, but has no part in a client's matter. Client data is seen only
  by those who work on it, so a compromised or curious IT account cannot read what clients wrote.
explanation: >-
  Least privilege: each role gets only what its work needs.
```

## Hands-on

`main.py` gives you `GROUP_ROLES`, `ROLES`, `ROUTES`, `CLIENT_DATA`, the three replies (`SIGN_IN`, `NOT_ALLOWED`, `OVERAGE`), `GroupsOverage`, `read_claims` (step 4.1's checks, with one key), `make_app` and `demo()`. Write four functions, and read `test_main.py` first:

- `roles(claims)`: the service's roles from the token's groups.
- `allowed(needed, have)`: whether the caller holds one of a route's roles.
- `decision(claims, method, route)`: 401, 403 or 200, with the reply's text.
- `table_problems(routes)`: what is wrong with a route table.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/42`): what each role gets on each route, and the table's own check.

## Recap and next

Every route is open to the least set of roles, a missing role is never every role, and a signed-in person without the right gets 403. **Next:** step 4.3. The tokens so far arrive ready-made; the next step gets one in the browser, through the firm's own sign-in page.
