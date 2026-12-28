"""Step 4.1: every request to the intake service carries an access token, checked against the firm's identity
provider's published keys, found by their `kid`, with a key rotation handled and a 401 that says how to sign in.

Everything runs in memory: the tests make the identity provider's keys and sign the tokens themselves. No identity
provider, no network. Run it with `python main.py`.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException

# Invented: the firm's identity provider (Microsoft Entra ID's shape: https://login.microsoftonline.com/<tenant>/v2.0)
# and the intake service's own name there, its application ID URI, which is the audience of every token for it.
ISSUER = "https://login.acme-law.example/acme-law/v2.0"
AUDIENCE = "api://acme-law-intake"
# The only signing algorithm the service accepts, fixed in advance: RS256, RSA with SHA-256.
ALGORITHMS = ["RS256"]
# Seconds of allowance for clocks that differ a little between computers (course 3's step 2.2 uses the same).
LEEWAY_S = 30
# The claims every token must hold.
REQUIRED = ["iss", "aud", "sub", "exp", "iat"]
# The name the 401's WWW-Authenticate header gives the service.
REALM = "acme-law-intake"

# Microsoft's advice for a key cache (signing key rollover): fetch the key set again every hour; when a token names a
# key the cache does not have, fetch again at once, but no more often than every 5 minutes; and never trust a key set
# older than 24 hours.
REFRESH_S = 60 * 60
MIN_REFRESH_S = 5 * 60
MAX_AGE_S = 24 * 60 * 60


class TokenError(Exception):
    """The token is missing, malformed or not valid. The message is for the service's own log, never the caller."""


class KeySetUnavailable(Exception):
    """The identity provider's key set could not be fetched: raised by a cache's `fetch`."""


@dataclass
class KeyCache:
    """The identity provider's JSON Web Key Set (JWKS), as last fetched.

    `fetch` reads the key set from the provider's `jwks_uri` and raises KeySetUnavailable when it cannot. `clock` gives
    the time in seconds (time.monotonic, or a fake one in the tests). `keys` is the last key set fetched, `fetched_at`
    when, and `tried_at` when a fetch was last tried, whether it worked or not.
    """

    fetch: Callable[[], dict[str, Any]]
    clock: Callable[[], float] = time.monotonic
    keys: dict[str, Any] | None = None
    fetched_at: float | None = None
    tried_at: float | None = None
    fetches: list[float] = field(default_factory=list)


def refresh(cache: KeyCache) -> None:
    """Fetch the key set once. On success keep it, with the time. When the provider cannot be reached, keep the last
    key set that worked (Microsoft's "last known good"). Either way, note the attempt in `tried_at` and `fetches`."""
    now = cache.clock()
    cache.tried_at = now
    cache.fetches.append(now)
    try:
        keys = cache.fetch()
    except KeySetUnavailable:
        return
    cache.keys, cache.fetched_at = keys, now


def find_key(keys: dict[str, Any], kid: str | None) -> dict[str, Any] | None:
    """The key in a JWKS (`keys`, a mapping with a "keys" list) that the token's header names by `kid`, or None.

    A key counts only when its "kid" equals `kid` exactly, its "kty" (key type) is "RSA", its "use", if it has one, is
    "sig" (signing, not encryption), and its "alg", if it has one, is in ALGORITHMS. A `kid` of None finds nothing: a
    token that does not say which key signed it is refused, never checked against the first key.
    """
    if kid is None:
        return None
    for key in keys.get("keys") or []:
        if (
            key.get("kid") == kid
            and key.get("kty") == "RSA"
            and key.get("use", "sig") == "sig"
            and key.get("alg", ALGORITHMS[0]) in ALGORITHMS
        ):
            found: dict[str, Any] = key
            return found
    return None


def signing_key(cache: KeyCache, kid: str | None) -> dict[str, Any]:
    """The public key that signed a token, by its `kid`, from the cache, fetched again when Microsoft's advice says.

    In this order, with `now` from cache.clock() and `refresh` to fetch:
    1. When the key set is due (never fetched, or fetched REFRESH_S or more ago) and no fetch was tried in the last
       MIN_REFRESH_S: refresh.
    2. When there is still no key set, or the one there is was fetched MAX_AGE_S or more ago: raise
       TokenError("The identity provider's keys could not be fetched.").
    3. The key that find_key gives for `kid`, when there is one.
    4. Otherwise the provider may have rotated its keys: when no fetch was tried in the last MIN_REFRESH_S, refresh
       once and look again (steps 2 and 3).
    5. Otherwise: raise TokenError("No signing key has this token's kid."). Fetching on every unknown kid would let
       anyone make the service hammer the provider with made-up tokens.
    """
    now = cache.clock()

    def due(at: float | None, every: int) -> bool:
        return at is None or now - at >= every

    def known(kid: str | None) -> dict[str, Any] | None:
        if cache.keys is None or due(cache.fetched_at, MAX_AGE_S):
            raise TokenError("The identity provider's keys could not be fetched.")
        return find_key(cache.keys, kid)

    if due(cache.fetched_at, REFRESH_S) and due(cache.tried_at, MIN_REFRESH_S):
        refresh(cache)
    key = known(kid)
    if key is None and due(cache.tried_at, MIN_REFRESH_S):
        refresh(cache)
        key = known(kid)
    if key is None:
        raise TokenError("No signing key has this token's kid.")
    return key


def check_token(token: str, cache: KeyCache) -> dict[str, Any]:
    """The claims of an access token for the intake service, or TokenError.

    The key is the one signing_key finds for the `kid` in the token's header (read without checking it, only to find
    the key). Then PyJWT's jwt.decode checks, with the key as jwt.PyJWK(key, algorithm="RS256"):
    - the signature, with only ALGORITHMS allowed, whatever the header says;
    - the issuer, ISSUER, and the audience, AUDIENCE, exactly;
    - the expiry and the issue time, with LEEWAY_S seconds of allowance;
    - that every claim in REQUIRED is there.
    Any PyJWT error becomes TokenError naming the error's class (such as InvalidAudienceError), never the token.
    """
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        key = signing_key(cache, None if kid is None else str(kid))
        claims: dict[str, Any] = jwt.decode(
            token,
            jwt.PyJWK(key, algorithm=ALGORITHMS[0]),
            algorithms=ALGORITHMS,
            audience=AUDIENCE,
            issuer=ISSUER,
            leeway=LEEWAY_S,
            options={"verify_signature": True, "verify_aud": True, "require": REQUIRED},
        )
    except jwt.PyJWTError as error:
        raise TokenError(f"The token is not valid: {type(error).__name__}.") from None
    return claims


def bearer_token(authorization: str | None) -> str | None:
    """The token in an `Authorization` header, or None when the request brings no bearer token at all.

    - No header, an empty one, or another scheme (such as "Basic …"): None. The caller has not tried to sign in here.
    - "Bearer <token>", with the scheme in any case ("bearer" is the same scheme) and one or more spaces before the
      token: the token.
    - "Bearer" with no token, or with more than one word after it: raise TokenError("The Authorization header is not
      Bearer and one token.").
    """
    if not authorization or not authorization.strip():
        return None
    scheme, _, rest = authorization.strip().partition(" ")
    if scheme.lower() != "bearer":
        return None
    words = rest.split()
    if len(words) != 1:
        raise TokenError("The Authorization header is not Bearer and one token.")
    return words[0]


def challenge(error: str | None) -> str:
    """The `WWW-Authenticate` header of a 401, as RFC 6750 (bearer tokens) writes it.

    With no error, when the request had no token: 'Bearer realm="acme-law-intake"'. RFC 6750 says a reply to a
    request with no token should carry no error code, so the caller learns only how to sign in.
    With an error, when a token came and failed: 'Bearer realm="acme-law-intake", error="<error>"', such as
    error="invalid_token". Never why it failed: that is for the service's log.
    """
    found = f'Bearer realm="{REALM}"'
    return found if error is None else f'{found}, error="{error}"'


# What a caller is told on every 401: how to get in, never why the token failed.
SIGN_IN = "Sign in with your Acme Law account to use the intake service."


def make_app(cache: KeyCache) -> FastAPI:
    """The intake service, with one route that needs a valid token: GET /enquiries/{number}.

    A request with no bearer token gets 401 and challenge(None); a bad header or a token that fails check_token gets
    401 and challenge("invalid_token"). Both say SIGN_IN and nothing more. A valid token's `sub` is the caller.
    """
    app = FastAPI()

    def caller(authorization: Annotated[str | None, Header()] = None) -> dict[str, Any]:
        try:
            token = bearer_token(authorization)
            if token is None:
                raise HTTPException(401, SIGN_IN, headers={"WWW-Authenticate": challenge(None)})
            return check_token(token, cache)
        except TokenError:
            raise HTTPException(401, SIGN_IN, headers={"WWW-Authenticate": challenge("invalid_token")}) from None

    @app.get("/enquiries/{number}")
    def enquiry(number: str, claims: Annotated[dict[str, Any], Depends(caller)]) -> dict[str, str]:
        return {"enquiry": number, "caller": str(claims["sub"])}

    return app


def demo() -> None:
    """Sign a token with a key made here, check it, rotate the key, and show the 401s."""
    import asyncio

    import httpx
    from cryptography.hazmat.primitives.asymmetric import rsa

    def new_key(kid: str) -> tuple[Any, dict[str, Any]]:
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public: dict[str, Any] = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
        return private, {**public, "kid": kid, "use": "sig"}

    published = [new_key("2027-01")]
    clock = [0.0]  # the demo's own clock, in seconds, so it can step five minutes on at once
    cache = KeyCache(fetch=lambda: {"keys": [key for _, key in published]}, clock=lambda: clock[0])
    app = make_app(cache)

    def get(authorization: str | None = None) -> httpx.Response:
        async def call() -> httpx.Response:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://intake.acme-law.example") as client:
                headers = {} if authorization is None else {"Authorization": authorization}
                return await client.get("/enquiries/E-1001", headers=headers)

        return asyncio.run(call())

    def token(private: Any, kid: str) -> str:
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": "intake-officer-1", "iat": now, "exp": now + 600}
        return jwt.encode(claims, private, algorithm="RS256", headers={"kid": kid})

    print("No token:", get().headers["www-authenticate"])
    first = token(published[0][0], "2027-01")
    print("Valid token:", get(f"Bearer {first}").json())
    published.append(new_key("2027-02"))
    clock[0] += MIN_REFRESH_S  # five minutes later, the provider has rotated to a new key
    second = token(published[1][0], "2027-02")
    reply = get(f"Bearer {second}")
    print("Token signed with the new key:", reply.status_code, f"(fetches so far: {len(cache.fetches)})")
    reply = get("Bearer not-a-token")
    print("Bad token:", reply.status_code, reply.headers["www-authenticate"])


if __name__ == "__main__":
    demo()
