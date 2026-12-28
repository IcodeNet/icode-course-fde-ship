"""Step 4.3: the browser's sign-in. The authorisation code flow with PKCE, a state bound to the browser that started
it, the ID token's nonce checked, and a session cookie the page's scripts cannot read.

The firm's identity provider is played in memory by FakeIdentityProvider. No identity provider, no network. Run it
with `python main.py`.
"""

import base64
import hashlib
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

import jwt

# Invented: the firm's identity provider (Entra ID's shape), the intake web page's own registration there (its client
# id), and the address the provider sends the browser back to, which must match the registration exactly.
ISSUER = "https://login.acme-law.example/acme-law/v2.0"
AUTHORIZE = "https://login.acme-law.example/acme-law/oauth2/v2.0/authorize"
CLIENT_ID = "intake-web"
REDIRECT_URI = "https://intake.acme-law.example/signed-in"
SCOPE = "openid profile"
# A sign-in that is not finished within 10 minutes is started again.
STATE_TTL_S = 10 * 60
# The bytes of randomness in each state, nonce and code verifier: 32 bytes is 43 characters of base64url.
RANDOM_BYTES = 32
# The error codes the provider may send back to the browser: RFC 6749's seven (section 4.1.2.1,
# https://www.rfc-editor.org/info/rfc6749/), OpenID Connect's four for a sign-in that needs the person (section 3.1.2.6
# of https://openid.net/specs/openid-connect-core-1_0.html), and Entra ID's invalid_resource (the error table of
# https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow). The callback URL can be written
# by anyone, so only these are ever shown; any other value is shown as "unknown".
OAUTH_ERRORS = frozenset(
    {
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
    }
)
# At most 96 random bytes, so the verifier stays within RFC 7636's 43 to 128 characters (96 bytes are 128).
MAX_RANDOM_BYTES = 96
# The session cookie: its name (the __Host- prefix makes the browser refuse it unless it is Secure, for the whole
# site and for this host only) and its life, 8 hours, a working day.
SESSION_COOKIE = "__Host-intake-session"
SESSION_S = 8 * 60 * 60


class SignInError(Exception):
    """The sign-in cannot be finished. The message is shown to the person: it says what to do, never a code."""


class IdpError(Exception):
    """The identity provider refused a request: the message is its OAuth error code, such as invalid_grant."""


def b64url(data: bytes) -> str:
    """base64url with no padding (no trailing =), as PKCE and JWTs write bytes."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


@dataclass
class Pending:
    """A sign-in that has started and not finished: kept on the server, found by its state."""

    browser: str
    verifier: str
    nonce: str
    at: float


@dataclass
class FakeIdentityProvider:
    """The firm's identity provider, in memory, for one person (`user`, the claims of whoever signs in).

    `authorize(url)` plays the sign-in page: it reads the authorisation URL and gives the query the provider sends the
    browser back with, {"code", "state"}. `token(form)` plays the token endpoint: one use per code, the redirect URI
    the same as the one the code was issued for, and the code verifier checked against the code challenge (S256, or
    plain, which PKCE allows and this course never sends). It answers {"id_token", "access_token", "expires_in"} or
    raises IdpError("invalid_grant"). The ID token is signed with HS256 and a secret the fake holds, to keep the step
    short; Entra ID signs RS256, checked as step 4.1 checks an access token.
    """

    user: dict[str, Any]
    secret: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    codes: dict[str, dict[str, str]] = field(default_factory=dict)

    def authorize(self, url: str) -> dict[str, str]:
        query = dict(parse_qsl(urlsplit(url).query))
        if query.get("client_id") != CLIENT_ID or query.get("redirect_uri") != REDIRECT_URI:
            raise IdpError("invalid_request")
        if query.get("response_type") != "code" or "code_challenge" not in query:
            raise IdpError("invalid_request")
        code = secrets.token_urlsafe(16)
        self.codes[code] = query
        return {"code": code, "state": query.get("state", "")}

    def token(self, form: dict[str, str]) -> dict[str, Any]:
        issued = self.codes.pop(form.get("code", ""), None)
        if issued is None or form.get("grant_type") != "authorization_code":
            raise IdpError("invalid_grant")
        if form.get("client_id") != CLIENT_ID or form.get("redirect_uri") != issued["redirect_uri"]:
            raise IdpError("invalid_grant")
        verifier = form.get("code_verifier", "")
        if issued.get("code_challenge_method", "plain") == "S256":
            expected = b64url(hashlib.sha256(verifier.encode("ascii")).digest())
        else:
            expected = verifier
        if not secrets.compare_digest(expected, issued["code_challenge"]):
            raise IdpError("invalid_grant")
        now = int(time.time())
        claims = {**self.user, "iss": ISSUER, "aud": CLIENT_ID, "iat": now, "exp": now + 3600}
        if "nonce" in issued:
            claims["nonce"] = issued["nonce"]
        id_token = jwt.encode(claims, self.secret, algorithm="HS256")
        return {"id_token": id_token, "access_token": secrets.token_urlsafe(16), "expires_in": 3600}


def read_id_token(id_token: str, idp: FakeIdentityProvider) -> dict[str, Any]:
    """The ID token's claims, once its signature, issuer, audience (the web page's client id) and expiry are checked;
    raises SignInError otherwise."""
    try:
        claims: dict[str, Any] = jwt.decode(
            id_token, idp.secret, algorithms=["HS256"], audience=CLIENT_ID, issuer=ISSUER, leeway=30
        )
    except jwt.PyJWTError:
        raise SignInError("The sign-in could not be checked; sign in again.") from None
    return claims


def pkce_pair(random: bytes) -> tuple[str, str]:
    """PKCE's code verifier and code challenge (RFC 7636), from fresh random bytes.

    - fewer than RANDOM_BYTES bytes: raise ValueError("A code verifier needs at least 32 random bytes.");
    - more than MAX_RANDOM_BYTES: raise ValueError("A code verifier takes at most 96 random bytes, 128 characters.");
    - the verifier is b64url(random): 43 characters for 32 bytes, from A-Z, a-z, 0-9, - and _ only;
    - the challenge, method S256, is b64url of the SHA-256 hash of the verifier's ASCII text.
    """
    if len(random) < RANDOM_BYTES:
        raise ValueError("A code verifier needs at least 32 random bytes.")
    if len(random) > MAX_RANDOM_BYTES:
        raise ValueError("A code verifier takes at most 96 random bytes, 128 characters.")
    verifier = b64url(random)
    return verifier, b64url(hashlib.sha256(verifier.encode("ascii")).digest())


def start_sign_in(
    pending: dict[str, Pending], now: float, random: Callable[[int], bytes] = secrets.token_bytes
) -> tuple[str, str]:
    """Start a sign-in: the URL to send the browser to, and the id of the browser that started it.

    Each of these is b64url(random(RANDOM_BYTES)), made in this order: the browser id (the service sets it in a short
    cookie on the browser), the state, the nonce, then the PKCE pair from pkce_pair(random(RANDOM_BYTES)).
    pending[state] keeps Pending(browser, verifier, nonce, now). The URL is AUTHORIZE, "?", and these query parameters
    in this order, URL-encoded: client_id, response_type=code, redirect_uri, scope (SCOPE), state, nonce,
    code_challenge, code_challenge_method=S256. The verifier never leaves the server.
    """
    browser = b64url(random(RANDOM_BYTES))
    state = b64url(random(RANDOM_BYTES))
    nonce = b64url(random(RANDOM_BYTES))
    verifier, challenge = pkce_pair(random(RANDOM_BYTES))
    pending[state] = Pending(browser, verifier, nonce, now)
    query = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPE,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE}?{urlencode(query)}", browser


def finish_sign_in(
    pending: dict[str, Pending], query: dict[str, str], browser: str | None, idp: FakeIdentityProvider, now: float
) -> dict[str, Any]:
    """Finish a sign-in from the query the provider sent the browser back with: the person's ID token claims.

    In this order, each raising SignInError with the text given:
    1. Take the Pending for query["state"] out of `pending`, so a state is used once whatever happens next. No state,
       or one that is not there: "The sign-in did not start here; sign in again."
    2. `browser` (the id from the browser's cookie) is not the one that started it: "The sign-in did not start in
       this browser; sign in again."
    3. Started STATE_TTL_S seconds ago or more: "The sign-in took too long; sign in again."
    4. The query has an "error": "The identity provider refused the sign-in: <error>.", where <error> is the code if
       it is in OAUTH_ERRORS and "unknown" otherwise (never the error_description, which is free text). The state
       was used up in step 1, so an error callback cannot be played again either.
    5. Redeem the code: idp.token with grant_type authorization_code, client_id, code, redirect_uri and the
       Pending's code_verifier. IdpError: "The sign-in could not be finished; sign in again."
    6. read_id_token on the reply's id_token; its "nonce" is not the Pending's: "The sign-in could not be checked;
       sign in again."
    """
    state = query.get("state")
    started = pending.pop(state, None) if state else None
    if started is None:
        raise SignInError("The sign-in did not start here; sign in again.")
    if browser is None or not secrets.compare_digest(browser, started.browser):
        raise SignInError("The sign-in did not start in this browser; sign in again.")
    if now - started.at >= STATE_TTL_S:
        raise SignInError("The sign-in took too long; sign in again.")
    if "error" in query:
        code = query["error"] if query["error"] in OAUTH_ERRORS else "unknown"
        raise SignInError(f"The identity provider refused the sign-in: {code}.")
    form = {
        "grant_type": "authorization_code",
        "client_id": CLIENT_ID,
        "code": query.get("code", ""),
        "redirect_uri": REDIRECT_URI,
        "code_verifier": started.verifier,
    }
    try:
        reply = idp.token(form)
    except IdpError:
        raise SignInError("The sign-in could not be finished; sign in again.") from None
    claims = read_id_token(str(reply.get("id_token", "")), idp)
    if claims.get("nonce") != started.nonce:
        raise SignInError("The sign-in could not be checked; sign in again.")
    return claims


def session_cookie(session_id: str) -> str:
    """The Set-Cookie header for a new session: SESSION_COOKIE=<session_id>, then Path=/, Max-Age (SESSION_S),
    Secure (sent over HTTPS only), HttpOnly (the page's scripts cannot read it) and SameSite=Lax (not sent on another
    site's requests, except when the person follows a link here), in that order, separated by "; ".
    """
    return f"{SESSION_COOKIE}={session_id}; Path=/; Max-Age={SESSION_S}; Secure; HttpOnly; SameSite=Lax"


def demo() -> None:
    """A whole sign-in, then the same callback played again, and one from another browser."""
    idp = FakeIdentityProvider({"sub": "fee-earner-7", "name": "Priya Shah (invented)"})
    pending: dict[str, Pending] = {}
    url, browser = start_sign_in(pending, now=0.0)
    print("Send the browser to:", url[:90], "…")
    back = idp.authorize(url)
    claims = finish_sign_in(pending, back, browser, idp, now=20.0)
    print("Signed in:", claims["sub"], "|", session_cookie(b64url(secrets.token_bytes(32)))[:40], "…")
    try:
        finish_sign_in(pending, back, browser, idp, now=30.0)
    except SignInError as error:
        print("The same callback again:", error)
    # Someone starts a sign-in in their own browser and sends the callback link to another person.
    url, _ = start_sign_in(pending, now=40.0)
    try:
        finish_sign_in(pending, idp.authorize(url), "another-browser", idp, now=50.0)
    except SignInError as error:
        print("A callback from another browser:", error)


if __name__ == "__main__":
    demo()
