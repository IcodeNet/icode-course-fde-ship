"""Tests for step 4.2. Tokens are signed here with a key made here: no identity provider, no network."""

import asyncio
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from main import (
    AUDIENCE,
    GROUP_ROLES,
    ISSUER,
    NOT_ALLOWED,
    OVERAGE,
    ROUTES,
    SIGN_IN,
    GroupsOverage,
    allowed,
    decision,
    make_app,
    roles,
    table_problems,
)

GROUP = {role: group for group, role in GROUP_ROLES.items()}
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OUTSIDE = "0d9c4b21-5e7a-4f38-9b6c-2a1e8f7d3c99"  # invented: a group the intake service does not know


def person(*names, **claims):
    return {"sub": "staff-1", "groups": [GROUP.get(name, name) for name in names], **claims}


# roles: from the firm's groups, and never more than the groups give.


def test_each_group_gives_its_role_and_other_groups_give_none():
    assert roles(person("intake-officer")) == {"intake-officer"}
    assert roles(person("fee-earner", "supervisor", OUTSIDE)) == {"fee-earner", "supervisor"}
    assert roles(person(OUTSIDE)) == frozenset()


def test_no_groups_claim_means_no_roles_never_every_role():
    assert roles({"sub": "staff-1"}) == frozenset()
    assert roles({"sub": "staff-1", "groups": []}) == frozenset()
    assert roles({"sub": "staff-1", "groups": GROUP["supervisor"]}) == frozenset()


def test_a_groups_overage_is_refused_rather_than_guessed():
    overage = {"sub": "staff-1", "_claim_names": {"groups": "src1"}, "_claim_sources": {"src1": {"endpoint": "x"}}}
    with pytest.raises(GroupsOverage):
        roles(overage)
    assert roles({**person("fee-earner"), "_claim_names": {"email": "src1"}}) == {"fee-earner"}


# allowed: at least one of the roles a route needs.


def test_one_matching_role_is_enough_and_none_is_not():
    assert allowed(frozenset({"fee-earner", "supervisor"}), frozenset({"supervisor"}))
    assert not allowed(frozenset({"supervisor"}), frozenset({"fee-earner", "intake-officer"}))
    assert not allowed(frozenset({"supervisor"}), frozenset())


def test_a_route_that_needs_no_role_is_open_to_nobody():
    assert not allowed(frozenset(), frozenset({"supervisor", "it-admin"}))


# decision: 401 for no sign-in, 403 for no right, 200 otherwise.


def test_no_token_is_401():
    assert decision(None, "GET", "/enquiries/{number}") == (401, SIGN_IN)


def test_signed_in_without_the_role_is_403_not_401():
    assert decision(person("fee-earner"), "POST", "/enquiries/{number}/decision") == (403, NOT_ALLOWED)
    assert decision(person(), "GET", "/enquiries/{number}") == (403, NOT_ALLOWED)


def test_it_reads_no_enquiry_and_the_supervisor_decides():
    assert decision(person("it-admin"), "GET", "/enquiries/{number}") == (403, NOT_ALLOWED)
    assert decision(person("it-admin"), "GET", "/admin/status") == (200, "")
    assert decision(person("supervisor"), "POST", "/enquiries/{number}/decision") == (200, "")
    assert decision(person("intake-officer"), "post", "/enquiries") == (200, "")


def test_a_route_not_in_the_table_is_open_to_nobody():
    assert decision(person(*GROUP), "GET", "/admin/users") == (403, NOT_ALLOWED)
    assert decision(person(*GROUP), "DELETE", "/enquiries/{number}") == (403, NOT_ALLOWED)


def test_an_overage_is_403_with_what_to_do():
    assert decision({"sub": "staff-1", "_claim_names": {"groups": "src1"}}, "GET", "/audit") == (403, OVERAGE)


# table_problems: the table itself, read before it ships.


def test_the_firms_table_has_no_problems():
    assert table_problems(ROUTES) == []


def test_an_empty_route_an_unknown_role_and_it_on_client_data_are_named():
    table = {
        ("GET", "/enquiries/{number}"): frozenset({"fee-earner", "it-admin"}),
        ("GET", "/reports"): frozenset(),
        ("POST", "/enquiries"): frozenset({"receptionist", "admin", "intake-officer"}),
        ("GET", "/admin/status"): frozenset({"it-admin"}),
    }
    assert table_problems(table) == [
        "GET /enquiries/{number} lets IT read client data.",
        "GET /reports needs no role, so nobody can use it; name the roles that need it.",
        "POST /enquiries names admin, which no group gives.",
        "POST /enquiries names receptionist, which no group gives.",
    ]


# The service over HTTP, in memory.


def token(claims):
    now = int(time.time())
    body = {"iss": ISSUER, "aud": AUDIENCE, "iat": now, "exp": now + 600, **claims}
    return jwt.encode(body, KEY, algorithm="RS256")


def call(method, path, claims=None, authorization=None):
    app = make_app(KEY.public_key())

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://intake.acme-law.example") as client:
            headers = {} if claims is None else {"Authorization": f"Bearer {token(claims)}"}
            if authorization is not None:
                headers = {"Authorization": authorization}
            return await client.request(method, path, headers=headers)

    return asyncio.run(run())


def test_the_service_answers_by_role():
    assert call("GET", "/enquiries/E-1001", person("fee-earner")).status_code == 200
    assert call("POST", "/enquiries/E-1001/decision", person("supervisor")).status_code == 200


def test_the_service_answers_401_with_a_challenge_and_403_without_one():
    missing = call("GET", "/enquiries/E-1001")
    assert missing.status_code == 401 and missing.headers["www-authenticate"] == 'Bearer realm="acme-law-intake"'
    bad = call("GET", "/enquiries/E-1001", person("fee-earner", iss="https://login.example/someone-else/v2.0"))
    assert bad.status_code == 401
    assert bad.headers["www-authenticate"] == 'Bearer realm="acme-law-intake", error="invalid_token"'
    # The scheme is matched in any case; another scheme is no bearer token, so it gets no error code.
    lower = call("GET", "/enquiries/E-1001", authorization="bearer not-a-token")
    assert call("GET", "/enquiries/E-1001", authorization=f"bearer {token(person('fee-earner'))}").status_code == 200
    assert lower.headers["www-authenticate"] == 'Bearer realm="acme-law-intake", error="invalid_token"'
    basic = call("GET", "/enquiries/E-1001", authorization="Basic c3RhZmYtMTpwYXNzd29yZA==")
    assert basic.status_code == 401 and basic.headers["www-authenticate"] == 'Bearer realm="acme-law-intake"'
    refused = call("POST", "/enquiries/E-1001/decision", person("fee-earner"))
    assert refused.status_code == 403 and "www-authenticate" not in refused.headers
    assert refused.json() == {"detail": NOT_ALLOWED}
    assert call("GET", "/admin/users", person(*GROUP)).status_code == 403
