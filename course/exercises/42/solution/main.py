"""Step 4.2: a signed-in caller is not yet an allowed one. The firm's groups become the service's roles, each route
is open to the least set of roles that needs it, and a signed-in caller without the role gets 403, not 401.

Everything runs in memory: the tests sign tokens with a key made in the test. No identity provider, no network. Run
it with `python main.py`.
"""

from typing import Annotated, Any

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Request

# Invented: the firm's identity provider and the intake service's name there (step 4.1).
ISSUER = "https://login.acme-law.example/acme-law/v2.0"
AUDIENCE = "api://acme-law-intake"

# Invented: the firm's security groups in Entra ID, by object id (the id Entra ID writes into a token's `groups`
# claim; a group's display name can change, its object id cannot), and the role each gives in the intake service.
GROUP_ROLES: dict[str, str] = {
    "3c1e7a52-0b6d-4f0e-9a41-5d2b8c7e1f01": "intake-officer",  # Acme Law: intake team
    "8a4f2d19-6e3b-4c7a-b250-1f9e0d3c6a02": "fee-earner",  # Acme Law: solicitors and paralegals
    "b7d03e6c-2a58-4f91-8c1d-4e6a9b2f0d03": "supervisor",  # Acme Law: supervising partners
    "e2c95b47-7f14-4d3a-a6e8-0c5d1b9a3e04": "it-admin",  # Acme Law: IT team
}
ROLES = frozenset(GROUP_ROLES.values())

# Each route of the intake service and the least set of roles that needs it. A route not listed is open to nobody.
ROUTES: dict[tuple[str, str], frozenset[str]] = {
    ("POST", "/enquiries"): frozenset({"intake-officer"}),
    ("GET", "/enquiries/{number}"): frozenset({"intake-officer", "fee-earner", "supervisor"}),
    ("POST", "/enquiries/{number}/decision"): frozenset({"supervisor"}),
    ("GET", "/audit"): frozenset({"supervisor"}),
    ("GET", "/admin/status"): frozenset({"it-admin"}),
}
# Routes that show what a client wrote. IT administers the service, and reads no client's enquiry.
CLIENT_DATA = ("/enquiries",)

SIGN_IN = "Sign in with your Acme Law account to use the intake service."
NOT_ALLOWED = "Your role does not allow this."
OVERAGE = (
    "Your account is in too many groups for the token to list them; ask IT to assign you the intake service's groups "
    "directly."
)


class GroupsOverage(Exception):
    """The token has no `groups` claim because the person is in too many groups: Entra ID's "groups overage"."""


def roles(claims: dict[str, Any]) -> frozenset[str]:
    """The intake service's roles for the person a token's claims describe.

    - When `_claim_names` (a mapping) has "groups", Entra ID left the groups out because there are too many (over 200
      in a JWT): raise GroupsOverage. Guessing would be wrong both ways.
    - Otherwise each id in `groups` (a list) that GROUP_ROLES knows gives its role; other groups give none.
    - No `groups` claim, or one that is not a list: no roles at all, never every role.
    """
    names = claims.get("_claim_names")
    if isinstance(names, dict) and "groups" in names:
        raise GroupsOverage("The token's groups claim was left out: too many groups.")
    groups = claims.get("groups")
    if not isinstance(groups, list):
        return frozenset()
    return frozenset(GROUP_ROLES[group] for group in groups if group in GROUP_ROLES)


def allowed(needed: frozenset[str], have: frozenset[str]) -> bool:
    """True when the caller holds at least one of the roles a route needs. A route that needs no role is open to
    nobody: an empty set is a mistake in the table, not a public route."""
    return bool(needed & have)


def decision(claims: dict[str, Any] | None, method: str, route: str) -> tuple[int, str]:
    """What the service answers a request for `route` (the path as written in ROUTES) with `method`, before it runs.

    - claims None (no valid token, step 4.1): (401, SIGN_IN). The caller is not signed in.
    - the person's roles cannot be known (GroupsOverage): (403, OVERAGE).
    - the route is not in ROUTES, or the caller holds none of its roles: (403, NOT_ALLOWED). The caller is signed in,
      and signing in again will not help, so the answer is 403, never 401.
    - otherwise (200, "").
    """
    if claims is None:
        return 401, SIGN_IN
    try:
        have = roles(claims)
    except GroupsOverage:
        return 403, OVERAGE
    if not allowed(ROUTES.get((method.upper(), route), frozenset()), have):
        return 403, NOT_ALLOWED
    return 200, ""


def table_problems(routes: dict[tuple[str, str], frozenset[str]]) -> list[str]:
    """What is wrong with a route table, route by route in its order. Empty means none.

    - a route with no role: "<METHOD> <path> needs no role, so nobody can use it; name the roles that need it."
    - a role that is not one of ROLES: "<METHOD> <path> names <role>, which no group gives." (roles in sorted order)
    - "it-admin" on a route whose path starts with one of CLIENT_DATA: "<METHOD> <path> lets IT read client data."
    """
    problems: list[str] = []
    for (method, path), needed in routes.items():
        route = f"{method} {path}"
        if not needed:
            problems.append(f"{route} needs no role, so nobody can use it; name the roles that need it.")
        problems += [f"{route} names {role}, which no group gives." for role in sorted(needed - ROLES)]
        if "it-admin" in needed and path.startswith(CLIENT_DATA):
            problems.append(f"{route} lets IT read client data.")
    return problems


def read_claims(authorization: str | None, key: Any) -> dict[str, Any] | None:
    """The claims of the bearer token in an Authorization header, checked as step 4.1 checks them, with one public
    `key` in place of the JWKS; None when there is no valid token."""
    scheme, _, token = (authorization or "").strip().partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    try:
        claims: dict[str, Any] = jwt.decode(
            token.strip(),
            key,
            algorithms=["RS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
            leeway=30,
            options={"require": ["iss", "aud", "sub", "exp", "iat"]},
        )
    except jwt.PyJWTError:
        return None
    return claims


def make_app(key: Any) -> FastAPI:
    """The intake service: every route in ROUTES, each behind `decision`. 401 carries step 4.1's WWW-Authenticate:
    with error="invalid_token" when a bearer token came and failed, with no error code when none came. 403 carries
    none, because signing in again does not help."""
    app = FastAPI()

    def guard(request: Request, authorization: Annotated[str | None, Header()] = None) -> dict[str, Any]:
        claims = read_claims(authorization, key)
        route = request.scope["route"].path
        status, reason = decision(claims, request.method, route)
        if status == 401:
            scheme = (authorization or "").strip().partition(" ")[0]
            sent = scheme.lower() == "bearer"
            challenge = 'Bearer realm="acme-law-intake"' + (', error="invalid_token"' if sent else "")
            raise HTTPException(401, reason, headers={"WWW-Authenticate": challenge})
        if status != 200:
            raise HTTPException(status, reason)
        assert claims is not None
        return claims

    Caller = Annotated[dict[str, Any], Depends(guard)]

    @app.post("/enquiries")
    def create(caller: Caller) -> dict[str, str]:
        return {"enquiry": "E-1002", "by": str(caller["sub"])}

    @app.get("/enquiries/{number}")
    def read(number: str, caller: Caller) -> dict[str, str]:
        return {"enquiry": number, "by": str(caller["sub"])}

    @app.post("/enquiries/{number}/decision")
    def decide(number: str, caller: Caller) -> dict[str, str]:
        return {"enquiry": number, "decided by": str(caller["sub"])}

    @app.get("/audit")
    def audit(caller: Caller) -> dict[str, str]:
        return {"audit": "step 4.5", "by": str(caller["sub"])}

    @app.get("/admin/status")
    def status(caller: Caller) -> dict[str, str]:
        return {"status": "ok", "by": str(caller["sub"])}

    @app.get("/admin/users")
    def users(caller: Caller) -> dict[str, str]:  # not in ROUTES: open to nobody until someone decides who needs it
        return {"users": "none"}

    return app


def demo() -> None:
    """What each role gets on each route, and the table's own check."""
    for role in sorted(ROLES):
        group = next(group for group, given in GROUP_ROLES.items() if given == role)
        claims = {"sub": f"{role}-1", "groups": [group]}
        answers = [f"{method} {path}: {decision(claims, method, path)[0]}" for method, path in ROUTES]
        print(f"{role}:", "; ".join(answers))
    print("No token:", decision(None, "GET", "/enquiries/{number}"))
    print("Table problems:", table_problems(ROUTES) or "none")


if __name__ == "__main__":
    demo()
