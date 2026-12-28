"""Tests for step 4.1. The identity provider is played in memory: its keys are made here and its tokens signed here.
No identity provider, no network."""

import asyncio
import base64
import hashlib
import hmac
import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from main import (
    AUDIENCE,
    ISSUER,
    MAX_AGE_S,
    MIN_REFRESH_S,
    REFRESH_S,
    SIGN_IN,
    KeyCache,
    KeySetUnavailable,
    TokenError,
    bearer_token,
    challenge,
    check_token,
    find_key,
    make_app,
    signing_key,
)

# Each key is made once for the whole file: an RSA key takes a moment to make.
KEYS = {kid: rsa.generate_private_key(public_exponent=65537, key_size=2048) for kid in ("2027-01", "2027-02", "other")}


def public(kid, **extra):
    found = jwt.algorithms.RSAAlgorithm.to_jwk(KEYS[kid].public_key(), as_dict=True)
    return {**found, "kid": kid, "use": "sig", **extra}


def token(kid="2027-01", signer=None, headers=None, **claims):
    now = int(time.time())
    body = {"iss": ISSUER, "aud": AUDIENCE, "sub": "intake-officer-1", "iat": now, "exp": now + 600, **claims}
    body = {name: value for name, value in body.items() if value is not None}
    return jwt.encode(body, KEYS[signer or kid], algorithm="RS256", headers={"kid": kid, **(headers or {})})


class Provider:
    """The identity provider's key set, which the tests change, and a clock they move."""

    def __init__(self, *kids):
        self.keys = [public(kid) for kid in kids]
        self.down = False
        self.now = 1000.0

    def fetch(self):
        if self.down:
            raise KeySetUnavailable("login.acme-law.example did not answer")
        return {"keys": list(self.keys)}

    def cache(self):
        return KeyCache(fetch=self.fetch, clock=lambda: self.now)


# find_key: the key the token names, and only a signing key.


def test_the_key_is_found_by_its_kid_among_several():
    keys = {"keys": [public("2027-01"), public("2027-02")]}
    assert find_key(keys, "2027-02")["kid"] == "2027-02"
    assert find_key(keys, "2027-01")["kid"] == "2027-01"
    assert find_key(keys, "2027-03") is None
    assert find_key({"keys": []}, "2027-01") is None and find_key({}, "2027-01") is None


def test_a_token_with_no_kid_finds_no_key_even_a_key_with_no_kid():
    keys = {"keys": [{key: value for key, value in public("2027-01").items() if key != "kid"}]}
    assert find_key(keys, None) is None


def test_only_an_rsa_signing_key_for_rs256_counts():
    assert find_key({"keys": [public("2027-01", use="enc")]}, "2027-01") is None
    assert find_key({"keys": [public("2027-01", alg="HS256")]}, "2027-01") is None
    assert find_key({"keys": [{**public("2027-01"), "kty": "oct"}]}, "2027-01") is None
    assert find_key({"keys": [public("2027-01", alg="RS256")]}, "2027-01")["kid"] == "2027-01"
    without_use = {key: value for key, value in public("2027-01").items() if key != "use"}
    assert find_key({"keys": [without_use]}, "2027-01") == without_use


# signing_key: fetched once, again every hour, again at once for a rotated key, but never more than every 5 minutes.


def test_the_key_set_is_fetched_once_then_served_from_the_cache():
    provider = Provider("2027-01")
    cache = provider.cache()
    assert signing_key(cache, "2027-01")["kid"] == "2027-01"
    provider.now += 60
    assert signing_key(cache, "2027-01")["kid"] == "2027-01"
    assert cache.fetches == [1000.0]


def test_a_rotated_key_is_fetched_when_a_token_names_it():
    provider = Provider("2027-01")
    cache = provider.cache()
    signing_key(cache, "2027-01")
    provider.keys.append(public("2027-02"))
    provider.now += MIN_REFRESH_S
    assert signing_key(cache, "2027-02")["kid"] == "2027-02"
    assert cache.fetches == [1000.0, 1000.0 + MIN_REFRESH_S]


def test_an_unknown_kid_does_not_make_the_service_fetch_on_every_request():
    provider = Provider("2027-01")
    cache = provider.cache()
    signing_key(cache, "2027-01")
    for _ in range(20):
        provider.now += 10
        with pytest.raises(TokenError, match="No signing key has this token's kid."):
            signing_key(cache, "made-up")
    # 200 seconds of made-up kids, and not one fetch more.
    assert cache.fetches == [1000.0]
    provider.now = 1000.0 + MIN_REFRESH_S
    with pytest.raises(TokenError):
        signing_key(cache, "made-up")
    assert cache.fetches == [1000.0, 1000.0 + MIN_REFRESH_S]


def test_the_key_set_is_fetched_again_every_hour():
    provider = Provider("2027-01")
    cache = provider.cache()
    signing_key(cache, "2027-01")
    provider.now += REFRESH_S - 1
    signing_key(cache, "2027-01")
    provider.now += 1
    signing_key(cache, "2027-01")
    assert cache.fetches == [1000.0, 1000.0 + REFRESH_S]


def test_a_key_the_provider_removed_stops_working_at_the_next_fetch():
    provider = Provider("2027-01", "2027-02")
    cache = provider.cache()
    signing_key(cache, "2027-01")
    provider.keys = [public("2027-02")]
    provider.now += REFRESH_S
    with pytest.raises(TokenError, match="No signing key has this token's kid."):
        signing_key(cache, "2027-01")


def test_when_the_provider_is_down_the_last_good_key_set_is_used_for_up_to_a_day():
    provider = Provider("2027-01")
    cache = provider.cache()
    signing_key(cache, "2027-01")
    provider.down = True
    provider.now += REFRESH_S
    assert signing_key(cache, "2027-01")["kid"] == "2027-01"
    # A failed fetch is not tried again on the next request, only after MIN_REFRESH_S.
    provider.now += 1
    signing_key(cache, "2027-01")
    assert cache.fetches == [1000.0, 1000.0 + REFRESH_S]
    provider.now = 1000.0 + MAX_AGE_S
    with pytest.raises(TokenError, match="The identity provider's keys could not be fetched."):
        signing_key(cache, "2027-01")


def test_with_no_key_set_at_all_nothing_is_trusted():
    provider = Provider("2027-01")
    provider.down = True
    cache = provider.cache()
    with pytest.raises(TokenError, match="The identity provider's keys could not be fetched."):
        signing_key(cache, "2027-01")
    provider.down = False
    provider.now += MIN_REFRESH_S
    assert signing_key(cache, "2027-01")["kid"] == "2027-01"


# check_token: the signature by the named key, the algorithm, the issuer, the audience and the times.


def test_a_good_token_gives_its_claims():
    claims = check_token(token(), Provider("2027-01").cache())
    assert claims["sub"] == "intake-officer-1" and claims["aud"] == AUDIENCE


def test_a_token_whose_audience_is_a_list_with_the_service_in_it_is_fine():
    claims = check_token(token(aud=["api://acme-law-cms", AUDIENCE]), Provider("2027-01").cache())
    assert claims["sub"] == "intake-officer-1"


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(lambda: token(signer="other"), id="signed with another key"),
        pytest.param(lambda: token(kid="2027-02"), id="names a key the provider does not have"),
        pytest.param(lambda: token(aud="api://acme-law-cms"), id="for the case management system"),
        pytest.param(lambda: token(aud="api://acme-law-intake-test"), id="for another service with a longer name"),
        pytest.param(lambda: token(iss="https://login.example/someone-else/v2.0"), id="from another issuer"),
        pytest.param(lambda: token(exp=int(time.time()) - 60), id="expired a minute ago"),
        pytest.param(lambda: token(exp=None), id="with no expiry"),
        pytest.param(lambda: token(sub=None), id="with no subject"),
        pytest.param(lambda: token(iat=None), id="with no issue time"),
        pytest.param(lambda: token(aud=None), id="with no audience"),
        pytest.param(lambda: "not.a.token", id="not a token"),
    ],
)
def test_a_bad_token_is_refused(bad):
    with pytest.raises(TokenError, match="^The token is not valid: |^No signing key"):
        check_token(bad(), Provider("2027-01").cache())


def test_an_unsigned_token_is_refused():
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": "intake-officer-1", "iat": now, "exp": now + 600}
    unsigned = jwt.encode(claims, None, algorithm="none", headers={"kid": "2027-01"})
    with pytest.raises(TokenError, match="^The token is not valid: "):
        check_token(unsigned, Provider("2027-01").cache())


def test_a_token_signed_with_the_public_key_as_a_shared_secret_is_refused():
    # The classic confusion: HS256 (a shared secret) with the RSA public key, which anyone can read, as the secret.
    def part(data):
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    now = int(time.time())
    claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": "intake-officer-1", "iat": now, "exp": now + 600}
    signed = f"{part({'alg': 'HS256', 'typ': 'JWT', 'kid': '2027-01'})}.{part(claims)}"
    secret = json.dumps(public("2027-01")).encode()
    mac = hmac.new(secret, signed.encode(), hashlib.sha256).digest()
    forged = f"{signed}.{base64.urlsafe_b64encode(mac).rstrip(b'=').decode()}"
    with pytest.raises(TokenError, match="^The token is not valid: "):
        check_token(forged, Provider("2027-01").cache())


def test_a_token_that_expired_moments_ago_is_still_fine_for_clock_drift():
    try:
        claims = check_token(token(exp=int(time.time()) - 10), Provider("2027-01").cache())
    except TokenError:
        pytest.fail("a token 10 seconds past its expiry is refused: no allowance for clock drift")
    assert claims["sub"] == "intake-officer-1"


def test_the_reason_names_the_error_never_the_token():
    bad = token(aud="api://acme-law-cms")
    with pytest.raises(TokenError) as caught:
        check_token(bad, Provider("2027-01").cache())
    assert str(caught.value) == "The token is not valid: InvalidAudienceError." and bad not in str(caught.value)
    assert caught.value.__cause__ is None


# bearer_token and challenge: what the header holds, and what a 401 says.


def test_the_bearer_token_is_read_from_the_header_in_any_case():
    assert bearer_token("Bearer abc.def.ghi") == "abc.def.ghi"
    assert bearer_token("bearer abc.def.ghi") == "abc.def.ghi"
    assert bearer_token("BEARER   abc.def.ghi  ") == "abc.def.ghi"


def test_no_header_or_another_scheme_is_no_token_at_all():
    for header in (None, "", "   ", "Basic aW50YWtlOnBhc3N3b3Jk", "Bearerabc"):
        assert bearer_token(header) is None, header


def test_bearer_with_no_token_or_more_than_one_is_refused():
    for header in ("Bearer", "Bearer   ", "Bearer one two"):
        with pytest.raises(TokenError, match="not Bearer and one token"):
            bearer_token(header)


def test_a_401_with_no_token_carries_no_error_code():
    assert challenge(None) == 'Bearer realm="acme-law-intake"'
    assert challenge("invalid_token") == 'Bearer realm="acme-law-intake", error="invalid_token"'


# The service over HTTP, in memory.


def get(app, authorization=None):
    async def call():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://intake.acme-law.example") as client:
            headers = {} if authorization is None else {"Authorization": authorization}
            return await client.get("/enquiries/E-1001", headers=headers)

    return asyncio.run(call())


def test_the_service_lets_a_good_token_in():
    reply = get(make_app(Provider("2027-01").cache()), f"Bearer {token()}")
    assert reply.status_code == 200 and reply.json() == {"enquiry": "E-1001", "caller": "intake-officer-1"}


def test_the_service_answers_401_with_a_challenge_and_no_reason():
    app = make_app(Provider("2027-01").cache())
    missing = get(app)
    assert missing.status_code == 401 and missing.headers["www-authenticate"] == 'Bearer realm="acme-law-intake"'
    for header in (f"Bearer {token(aud='api://acme-law-cms')}", "Bearer not-a-token", "Bearer"):
        reply = get(app, header)
        assert reply.status_code == 401, header
        assert reply.headers["www-authenticate"] == 'Bearer realm="acme-law-intake", error="invalid_token"'
        assert reply.json() == {"detail": SIGN_IN}


def test_the_service_takes_a_rotated_key_without_a_restart():
    provider = Provider("2027-01")
    app = make_app(provider.cache())
    assert get(app, f"Bearer {token()}").status_code == 200
    provider.keys.append(public("2027-02"))
    provider.now += MIN_REFRESH_S
    assert get(app, f"Bearer {token(kid='2027-02')}").status_code == 200
