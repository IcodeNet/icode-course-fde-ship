"""Step 4.4: one service calling another. The intake service signs in as itself with the client credentials flow,
gets a token for the case management system's audience only, keeps it until shortly before it expires, and never
passes a person's token on.

The firm's token endpoint is played in memory by the tests. No identity provider, no network. Run it with
`python main.py`.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

# Invented: the intake service's own registration in the firm's Entra ID (its client id), and the application ID URI
# of each system it calls: the case management system, where matters and conflicts are kept, and the document store.
CLIENT_ID = "acme-law-intake"
CMS = "api://acme-law-cms"
DOCUMENTS = "api://acme-law-documents"
# How the service proves who it is: a signed JWT the platform gives it (as step 2.2's pipeline did with GitHub's
# token), sent as a client assertion. No client secret is stored anywhere.
ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
# A cached token is replaced this many seconds before it expires, so no call leaves with a token about to lapse.
REFRESH_BEFORE_S = 5 * 60
# The headers of a person's request that a call to another system may carry: a request id, so the two systems' logs
# can be joined, and the person's language. Nothing that proves who anyone is.
FORWARDED = ("x-request-id", "accept-language")


class TokenEndpointError(Exception):
    """The token endpoint refused the request; the message is its OAuth error code."""


@dataclass
class TokenCache:
    """The service's own access tokens, by audience.

    `post` sends a form to the firm's token endpoint and gives its JSON reply ({"access_token", "token_type",
    "expires_in"}, with expires_in in seconds, as a number or as text) or raises TokenEndpointError. `assertion` gives
    a fresh signed assertion from the platform. `tokens` maps an audience to (token, expires_at), in the same seconds
    as `now`.
    """

    post: Callable[[dict[str, str]], dict[str, Any]]
    assertion: Callable[[], str]
    tokens: dict[str, tuple[str, float]] = field(default_factory=dict)


def token_request(audience: str, assertion: str) -> dict[str, str]:
    """The form for a client credentials token request for one audience, in this order: grant_type
    "client_credentials", client_id CLIENT_ID, scope "<audience>/.default" (Entra ID's form: every application
    permission the firm granted the service on that system), client_assertion_type ASSERTION_TYPE and
    client_assertion."""
    return {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "scope": f"{audience}/.default",
        "client_assertion_type": ASSERTION_TYPE,
        "client_assertion": assertion,
    }


def service_token(cache: TokenCache, audience: str, now: float) -> str:
    """The service's own access token for `audience`.

    The cached one while `now` is earlier than REFRESH_BEFORE_S before it expires. Otherwise a new one: post
    token_request(audience, cache.assertion()), keep (access_token, now + expires_in) under `audience`, and give it.
    A token for one audience is never given for another. TokenEndpointError is left to the caller.

    An `expires_in` that is not a number, or not a finite number above 0 ("inf" would keep a token for ever):
    raise TokenEndpointError("The token endpoint gave no usable expires_in."), and cache nothing.
    """
    cached = cache.tokens.get(audience)
    if cached is not None and now < cached[1] - REFRESH_BEFORE_S:
        return cached[0]
    reply = cache.post(token_request(audience, cache.assertion()))
    token = str(reply["access_token"])
    try:
        seconds = float(reply["expires_in"])
    except (TypeError, ValueError):
        raise TokenEndpointError("The token endpoint gave no usable expires_in.") from None
    if not math.isfinite(seconds) or seconds <= 0:
        raise TokenEndpointError("The token endpoint gave no usable expires_in.")
    cache.tokens[audience] = (token, now + seconds)
    return token


def cms_headers(incoming: dict[str, str], token: str) -> dict[str, str]:
    """The headers for a call to another system on behalf of a person's request.

    Only the FORWARDED headers of `incoming`, matched in any case and written in lower case, then "authorization":
    "Bearer <token>", the service's own token. The person's Authorization and Cookie, and every other header, stay
    behind: the other system did not issue them and must not trust them.
    """
    headers = {name.lower(): value for name, value in incoming.items()}
    kept = {name: value for name, value in headers.items() if name in FORWARDED}
    return {**kept, "authorization": f"Bearer {token}"}


def demo() -> None:
    """Three calls to the case management system in an hour: one token request, then a new token near expiry."""
    issued: list[dict[str, str]] = []

    def post(form: dict[str, str]) -> dict[str, Any]:
        issued.append(form)
        return {"access_token": f"cms-token-{len(issued)}", "token_type": "Bearer", "expires_in": "3599"}

    cache = TokenCache(post=post, assertion=lambda: "platform-assertion")
    person = {"Authorization": "Bearer the-persons-token", "X-Request-Id": "req-42", "Cookie": "__Host-intake=1"}
    for now in (0.0, 1800.0, 3400.0):
        print(f"at {now:>6.0f} s:", cms_headers(person, service_token(cache, CMS, now)))
    print("Token requests:", len(issued), "| scope:", issued[0]["scope"])


if __name__ == "__main__":
    demo()
