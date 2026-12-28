"""Tests for step 4.3. The identity provider is played in memory by FakeIdentityProvider: no network."""

import base64
import hashlib
import itertools
from urllib.parse import parse_qsl, urlsplit

import pytest

from main import (
    AUTHORIZE,
    CLIENT_ID,
    REDIRECT_URI,
    STATE_TTL_S,
    FakeIdentityProvider,
    SignInError,
    b64url,
    finish_sign_in,
    pkce_pair,
    session_cookie,
    start_sign_in,
)

PERSON = {"sub": "fee-earner-7", "name": "Invented Person"}


def counter():
    """Random bytes that differ on every call and are the same in every run, so a test can predict them."""
    numbers = itertools.count(1)
    return lambda size: bytes([next(numbers)]) * size


def query_of(url):
    return dict(parse_qsl(urlsplit(url).query))


def started(now=0.0):
    idp, pending = FakeIdentityProvider(dict(PERSON)), {}
    url, browser = start_sign_in(pending, now, counter())
    return idp, pending, url, browser


# pkce_pair: RFC 7636's verifier and S256 challenge.


def test_the_pair_matches_rfc_7636s_own_example():
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    random = base64.urlsafe_b64decode(verifier + "=")
    assert pkce_pair(random) == (verifier, "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")


def test_the_verifier_has_no_padding_and_only_allowed_characters():
    verifier, challenge = pkce_pair(bytes(range(200, 232)))
    assert len(verifier) == 43 and "=" not in verifier and "=" not in challenge
    assert set(verifier) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
    assert challenge == b64url(hashlib.sha256(verifier.encode()).digest()) != verifier


def test_too_little_randomness_is_refused():
    with pytest.raises(ValueError, match="at least 32 random bytes"):
        pkce_pair(b"\x01" * 31)


def test_too_much_randomness_is_refused_so_the_verifier_stays_within_128_characters():
    assert len(pkce_pair(b"\x01" * 96)[0]) == 128
    with pytest.raises(ValueError, match="at most 96 random bytes"):
        pkce_pair(b"\x01" * 97)


# start_sign_in: the URL, the server's record, and a different secret every time.


def test_the_url_asks_for_a_code_with_an_s256_challenge_and_keeps_the_verifier_on_the_server():
    _, pending, url, browser = started()
    assert url.startswith(AUTHORIZE + "?")
    query = query_of(url)
    assert list(query) == [
        "client_id",
        "response_type",
        "redirect_uri",
        "scope",
        "state",
        "nonce",
        "code_challenge",
        "code_challenge_method",
    ]
    assert query["client_id"] == CLIENT_ID and query["redirect_uri"] == REDIRECT_URI
    assert query["response_type"] == "code" and query["scope"] == "openid profile"
    assert query["code_challenge_method"] == "S256"
    record = pending[query["state"]]
    assert record.browser == browser == b64url(b"\x01" * 32)
    assert query["state"] == b64url(b"\x02" * 32) and query["nonce"] == record.nonce == b64url(b"\x03" * 32)
    assert record.verifier == b64url(b"\x04" * 32) and record.verifier not in url
    assert query["code_challenge"] == pkce_pair(b"\x04" * 32)[1]
    assert record.at == 0.0


def test_two_sign_ins_share_nothing():
    pending = {}
    first, browser_1 = start_sign_in(pending, 0.0)
    second, browser_2 = start_sign_in(pending, 0.0)
    a, b = query_of(first), query_of(second)
    assert browser_1 != browser_2 and len(pending) == 2
    assert all(a[name] != b[name] for name in ("state", "nonce", "code_challenge"))


# finish_sign_in: one use, this browser, in time, and the token for this sign-in.


def test_a_whole_sign_in_gives_the_persons_claims_and_uses_the_state_up():
    idp, pending, url, browser = started()
    claims = finish_sign_in(pending, idp.authorize(url), browser, idp, now=30.0)
    assert claims["sub"] == "fee-earner-7" and claims["aud"] == CLIENT_ID
    assert pending == {}


def test_a_callback_played_again_is_refused():
    idp, pending, url, browser = started()
    back = idp.authorize(url)
    finish_sign_in(pending, back, browser, idp, now=30.0)
    with pytest.raises(SignInError, match="did not start here"):
        finish_sign_in(pending, back, browser, idp, now=31.0)


def test_a_missing_or_unknown_state_is_refused():
    idp, pending, url, browser = started()
    back = idp.authorize(url)
    for query in ({"code": back["code"]}, {**back, "state": "made-up"}, {**back, "state": ""}):
        with pytest.raises(SignInError, match="did not start here"):
            finish_sign_in(pending, query, browser, idp, now=30.0)


def test_a_callback_from_another_browser_is_refused_and_uses_the_state_up():
    # Login cross-site request forgery: someone starts a sign-in as themselves and sends the callback to another.
    for other in ("another-browser", None):
        idp, pending, url, browser = started()
        back = idp.authorize(url)
        with pytest.raises(SignInError, match="did not start in this browser"):
            finish_sign_in(pending, back, other, idp, now=30.0)
        assert pending == {}
    # The browser that did start it cannot use the state now either: it was used up.
    with pytest.raises(SignInError, match="did not start here"):
        finish_sign_in(pending, back, browser, idp, now=30.0)


def test_a_slow_sign_in_is_refused():
    idp, pending, url, browser = started()
    back = idp.authorize(url)
    with pytest.raises(SignInError, match="took too long"):
        finish_sign_in(pending, back, browser, idp, now=STATE_TTL_S)
    idp, pending, url, browser = started()
    assert finish_sign_in(pending, idp.authorize(url), browser, idp, now=STATE_TTL_S - 1)["sub"] == "fee-earner-7"


def test_an_error_from_the_provider_names_only_its_code():
    idp, pending, url, browser = started()
    query = {"state": query_of(url)["state"], "error": "access_denied", "error_description": "AADSTS50105: <script>"}
    with pytest.raises(SignInError) as caught:
        finish_sign_in(pending, query, browser, idp, now=1.0)
    assert str(caught.value) == "The identity provider refused the sign-in: access_denied."


@pytest.mark.parametrize(
    "code",
    [
        "invalid_request",
        "unauthorized_client",
        "access_denied",
        "unsupported_response_type",
        "invalid_scope",
        "server_error",
        "temporarily_unavailable",
        "interaction_required",
        "login_required",
        "account_selection_required",
        "consent_required",
        "invalid_resource",
    ],
)
def test_each_known_error_code_is_shown_by_name(code):
    idp, pending, url, browser = started()
    with pytest.raises(SignInError) as caught:
        finish_sign_in(pending, {"state": query_of(url)["state"], "error": code}, browser, idp, now=1.0)
    assert str(caught.value) == f"The identity provider refused the sign-in: {code}."


def test_an_error_callback_from_another_browser_is_refused_for_the_browser():
    # The browser is checked before the error, so a callback sent to the wrong browser says so, not the provider's code.
    idp, pending, url, browser = started()
    query = {"state": query_of(url)["state"], "error": "access_denied"}
    with pytest.raises(SignInError, match="did not start in this browser"):
        finish_sign_in(pending, query, "another-browser", idp, now=1.0)
    assert pending == {}


def test_an_error_with_a_state_that_did_not_start_here_is_refused_as_such():
    idp, pending, url, browser = started()
    with pytest.raises(SignInError, match="did not start here"):
        finish_sign_in(pending, {"state": "made-up", "error": "access_denied"}, browser, idp, now=1.0)
    with pytest.raises(SignInError, match="did not start here"):
        finish_sign_in(pending, {"error": "access_denied"}, browser, idp, now=1.0)


def test_an_error_callback_uses_the_state_up():
    idp, pending, url, browser = started()
    query = {"state": query_of(url)["state"], "error": "access_denied"}
    with pytest.raises(SignInError, match="refused the sign-in"):
        finish_sign_in(pending, query, browser, idp, now=1.0)
    assert pending == {}
    with pytest.raises(SignInError, match="did not start here"):
        finish_sign_in(pending, query, browser, idp, now=2.0)


def test_an_error_code_rfc_6749_does_not_define_is_shown_as_unknown():
    # A near miss of a known code (evil_required, like login_required) is unknown too.
    for text in ("<b>Call the helpdesk to unlock your account</b>", "evil_required", "Access_Denied"):
        idp, pending, url, browser = started()
        query = {"state": query_of(url)["state"], "error": text}
        with pytest.raises(SignInError) as caught:
            finish_sign_in(pending, query, browser, idp, now=1.0)
        assert str(caught.value) == "The identity provider refused the sign-in: unknown.", text


def test_a_slow_error_callback_is_refused_for_its_age():
    # The age is checked before the error, so a late error callback says it took too long, not the provider's code.
    idp, pending, url, browser = started()
    query = {"state": query_of(url)["state"], "error": "access_denied"}
    with pytest.raises(SignInError, match="took too long"):
        finish_sign_in(pending, query, browser, idp, now=STATE_TTL_S + 1)
    assert pending == {}


def test_an_id_token_with_no_nonce_is_refused():
    idp, pending, url, browser = started()
    without_nonce = "&".join(part for part in url.split("&") if not part.startswith("nonce="))
    with pytest.raises(SignInError, match="could not be checked"):
        finish_sign_in(pending, idp.authorize(without_nonce), browser, idp, now=1.0)


def test_a_code_from_another_sign_in_fails_its_verifier():
    # A code stolen from someone else's sign-in, sent with this browser's state: PKCE makes it useless.
    idp, pending, url, browser = started()
    other_pending = {}
    other_url, _ = start_sign_in(other_pending, 0.0)
    stolen = idp.authorize(other_url)["code"]
    with pytest.raises(SignInError, match="could not be finished"):
        finish_sign_in(pending, {"state": query_of(url)["state"], "code": stolen}, browser, idp, now=1.0)


def test_an_id_token_for_another_sign_in_is_refused():
    idp, pending, url, browser = started()
    back = idp.authorize(url)
    pending[back["state"]].nonce = b64url(b"\x09" * 32)
    with pytest.raises(SignInError, match="could not be checked"):
        finish_sign_in(pending, back, browser, idp, now=1.0)


# session_cookie: what the browser keeps.


def test_the_session_cookie_is_secure_http_only_and_same_site():
    assert session_cookie("abc") == ("__Host-intake-session=abc; Path=/; Max-Age=28800; Secure; HttpOnly; SameSite=Lax")
