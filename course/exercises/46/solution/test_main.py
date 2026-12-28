"""Tests for step 4.4. The firm's token endpoint is played in memory: no identity provider, no network."""

import pytest

from main import (
    ASSERTION_TYPE,
    CLIENT_ID,
    CMS,
    DOCUMENTS,
    REFRESH_BEFORE_S,
    TokenCache,
    TokenEndpointError,
    cms_headers,
    service_token,
    token_request,
)


class Endpoint:
    """The token endpoint: one numbered token per request, for the audience asked for."""

    def __init__(self, expires_in=3600, refuse=False):
        self.forms, self.expires_in, self.refuse = [], expires_in, refuse

    def post(self, form):
        self.forms.append(form)
        if self.refuse:
            raise TokenEndpointError("invalid_client")
        audience = form["scope"].removesuffix("/.default")
        return {"access_token": f"{audience}#{len(self.forms)}", "token_type": "Bearer", "expires_in": self.expires_in}

    def cache(self):
        assertions = iter(f"assertion-{n}" for n in range(1, 100))
        return TokenCache(post=self.post, assertion=lambda: next(assertions))


# token_request: the service's own sign-in, with no secret.


def test_the_request_asks_for_the_audiences_default_scope_with_an_assertion():
    assert token_request(CMS, "signed-by-the-platform") == {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "scope": "api://acme-law-cms/.default",
        "client_assertion_type": ASSERTION_TYPE,
        "client_assertion": "signed-by-the-platform",
    }
    assert "client_secret" not in token_request(CMS, "x")


# service_token: cached, renewed before it lapses, one per audience.


def test_one_token_serves_many_calls():
    endpoint = Endpoint()
    cache = endpoint.cache()
    assert {service_token(cache, CMS, now) for now in (0.0, 60.0, 1800.0)} == {f"{CMS}#1"}
    assert len(endpoint.forms) == 1 and endpoint.forms[0]["client_assertion"] == "assertion-1"


def test_a_token_is_renewed_shortly_before_it_expires():
    endpoint = Endpoint(expires_in=3600)
    cache = endpoint.cache()
    service_token(cache, CMS, 0.0)
    assert service_token(cache, CMS, 3600 - REFRESH_BEFORE_S - 1) == f"{CMS}#1"
    assert service_token(cache, CMS, 3600 - REFRESH_BEFORE_S) == f"{CMS}#2"
    assert endpoint.forms[1]["client_assertion"] == "assertion-2"
    assert cache.tokens[CMS] == (f"{CMS}#2", 3600 - REFRESH_BEFORE_S + 3600)


def test_expires_in_given_as_text_counts_the_same():
    cache = Endpoint(expires_in="3599").cache()
    service_token(cache, CMS, 100.0)
    assert cache.tokens[CMS] == (f"{CMS}#1", 3699.0)


def test_an_expires_in_that_is_not_a_finite_positive_number_is_refused():
    for value in ("inf", float("inf"), "nan", -60, 0, "an hour", None):
        cache = Endpoint(expires_in=value).cache()
        with pytest.raises(TokenEndpointError, match="no usable expires_in"):
            service_token(cache, CMS, 0.0)
        assert cache.tokens == {}, value


def test_each_audience_has_its_own_token():
    endpoint = Endpoint()
    cache = endpoint.cache()
    assert service_token(cache, CMS, 0.0) == f"{CMS}#1"
    assert service_token(cache, DOCUMENTS, 1.0) == f"{DOCUMENTS}#2"
    assert service_token(cache, CMS, 2.0) == f"{CMS}#1"
    assert [form["scope"] for form in endpoint.forms] == [f"{CMS}/.default", f"{DOCUMENTS}/.default"]


def test_a_refusal_is_left_to_the_caller_and_nothing_is_cached():
    endpoint = Endpoint(refuse=True)
    cache = endpoint.cache()
    with pytest.raises(TokenEndpointError):
        service_token(cache, CMS, 0.0)
    assert cache.tokens == {}


# cms_headers: the service's token, never the person's.


def test_the_persons_token_and_cookie_stay_behind():
    incoming = {
        "Authorization": "Bearer the-persons-token",
        "Cookie": "__Host-intake-session=abc",
        "X-Request-Id": "req-42",
        "Accept-Language": "en-GB",
        "X-Forwarded-For": "192.0.2.10",
    }
    assert cms_headers(incoming, "cms-token") == {
        "x-request-id": "req-42",
        "accept-language": "en-GB",
        "authorization": "Bearer cms-token",
    }


def test_a_lower_case_authorization_is_not_passed_on_either():
    headers = cms_headers({"authorization": "Bearer the-persons-token"}, "cms-token")
    assert headers == {"authorization": "Bearer cms-token"}
    assert "the-persons-token" not in str(headers)
