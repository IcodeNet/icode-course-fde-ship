"""Step 2.2: signing in to the cloud with GitHub's OIDC token, played offline. A cloud trusts the pipeline only when
the token's claims meet the role's conditions: the trust policy of an AWS role, or an Azure federated credential.

Everything here reads recorded JSON files beside this one and tokens signed in the tests: no GitHub, no cloud and no
network. Run it with `python main.py`.
"""

import json
import re
from pathlib import Path
from typing import Any

import jwt

HERE = Path(__file__).parent

# Who signs GitHub Actions' OIDC tokens: the `iss` (issuer) claim of every one of them.
GITHUB_ISSUER = "https://token.actions.githubusercontent.com"
# The prefix of every condition key AWS reads from one of those tokens: token.actions.githubusercontent.com:sub is
# the token's `sub` claim, and so on.
KEY_PREFIX = "token.actions.githubusercontent.com:"
# The identity provider for GitHub in the firm's AWS account. 000000000000 is the account id LocalStack plays; a real
# account id is twelve other digits.
PROVIDER_ARN = "arn:aws:iam::000000000000:oidc-provider/token.actions.githubusercontent.com"
# The audience (`aud`) each cloud asks for: AWS's security token service, and Microsoft Entra ID's token exchange.
AWS_AUDIENCE = "sts.amazonaws.com"
AZURE_AUDIENCE = "api://AzureADTokenExchange"
# The subject (`sub`) of the production deploy job of acme-law/intake: a job with `environment: production`.
PRODUCTION = "repo:acme-law/intake:environment:production"


class TokenError(Exception):
    """A token that is not a valid GitHub OIDC token. The message never holds the token."""


def load(name: str) -> dict[str, Any]:
    """A recorded JSON file beside this one."""
    recorded: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return recorded


def read_token(token: str, keys: dict[str, Any]) -> dict[str, Any]:
    """The claims of a GitHub OIDC token, once its signature, issuer and times are checked.

    `keys` is a JSON Web Key Set (JWKS), the public keys GitHub publishes; the key is the one the token's header names
    by `kid`. Only RS256 is accepted. The audience is not checked here: the role's own conditions check it. Raises
    TokenError for anything else.
    """
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        found = [key for key in keys.get("keys", []) if key.get("kid") == kid]
        if not found:
            raise TokenError("No key in the key set has this token's kid.")
        claims: dict[str, Any] = jwt.decode(
            token,
            jwt.PyJWK(found[0]),
            algorithms=["RS256"],
            issuer=GITHUB_ISSUER,
            options={"verify_aud": False, "require": ["iss", "sub", "aud", "exp", "iat"]},
        )
    except jwt.PyJWTError as error:
        raise TokenError(f"The token is not valid: {type(error).__name__}.") from None
    return claims


def statements(policy: dict[str, Any]) -> list[dict[str, Any]]:
    """A policy's statements: `Statement` is one statement or a list of them."""
    statement = policy.get("Statement") or []
    return [statement] if isinstance(statement, dict) else list(statement)


def as_list(value: Any) -> list[Any]:
    """A policy value that may be one value or a list of them, as a list."""
    return list(value) if isinstance(value, list) else [value]


def string_like(pattern: str, value: str) -> bool:
    """IAM's StringLike: True when `value` matches `pattern` as a whole, with case counted.

    In the pattern, * matches any run of characters (none included) and ? exactly one; every other character matches
    only itself. "repo:acme-law/intake:*" matches every branch, tag and environment of acme-law/intake, and
    "repo:acme-law/*" every repository of acme-law.
    """
    parts = ("." if char == "?" else ".*" if char == "*" else re.escape(char) for char in pattern)
    return re.fullmatch("".join(parts), value, re.DOTALL) is not None


def condition_holds(condition: dict[str, Any], claims: dict[str, Any]) -> bool:
    """True when a statement's `Condition` holds for a token's claims, as IAM decides it.

    `condition` maps an operator to its keys, and each key to one value or a list of values:
    {"StringEquals": {"token.actions.githubusercontent.com:aud": "sts.amazonaws.com"}, "StringLike": {...}}.
    - Every operator and every key in it must hold.
    - A key holds when the claim matches any of its values: exactly with StringEquals, by string_like with StringLike.
    - A key without KEY_PREFIX, a claim the token does not have, or any other operator does not hold: this check
      knows only these two operators, and refuses what it cannot read rather than allowing it.
    An empty condition holds: a statement with no conditions trusts every token the provider signs.
    """
    for operator, keys in condition.items():
        if operator not in {"StringEquals", "StringLike"}:
            return False
        for key, values in keys.items():
            claim = claims.get(key.removeprefix(KEY_PREFIX)) if key.startswith(KEY_PREFIX) else None
            if not isinstance(claim, str):
                return False
            exact = operator == "StringEquals"
            if not any(str(v) == claim if exact else string_like(str(v), claim) for v in as_list(values)):
                return False
    return True


def federated(statement: dict[str, Any]) -> list[Any]:
    """The federated principals a statement names: its `Principal` `Federated`, one value or a list. A `Principal`
    of "*" (everyone) gives ["*"]; one with no `Federated` gives []."""
    principal = statement.get("Principal") or {}
    if principal == "*":
        return ["*"]
    return as_list(principal.get("Federated", [])) if isinstance(principal, dict) else []


def applies(statement: dict[str, Any], claims: dict[str, Any]) -> bool:
    """True when a statement is about GitHub's tokens taking this role, and its condition holds: its `Action` is or
    includes "sts:AssumeRoleWithWebIdentity", its federated principals include PROVIDER_ARN, and condition_holds for
    its `Condition` (none means {}). It reads only what it knows, so it is how an Allow is read: an Allow this check
    cannot read is not counted."""
    return (
        "sts:AssumeRoleWithWebIdentity" in as_list(statement.get("Action", []))
        and PROVIDER_ARN in federated(statement)
        and condition_holds(statement.get("Condition") or {}, claims)
    )


def may_apply(statement: dict[str, Any], claims: dict[str, Any]) -> bool:
    """How a Deny is read: True unless the check can see that the statement does not apply. Its actions may hold
    IAM's wildcards ("sts:*", "*", matched without case, as IAM matches actions); its principals may be PROVIDER_ARN
    or "*"; and in its `Condition`, an operator this check does not know (StringNotEquals, say) is taken as holding,
    while StringEquals and StringLike are read by condition_holds. So a Deny the check cannot read refuses the token,
    as an Allow it cannot read does not grant it."""
    action = "sts:assumerolewithwebidentity"
    actions = [str(value).lower() for value in as_list(statement.get("Action", []))]
    known = {
        operator: keys
        for operator, keys in (statement.get("Condition") or {}).items()
        if operator in {"StringEquals", "StringLike"}
    }
    return (
        any(string_like(pattern, action) for pattern in actions)
        and any(value in {PROVIDER_ARN, "*"} for value in federated(statement))
        and condition_holds(known, claims)
    )


def trusts(policy: dict[str, Any], claims: dict[str, Any]) -> bool:
    """True when a role's trust policy lets a token with these claims take the role, as IAM decides it: some
    statement with "Effect": "Allow" applies, and no statement with "Effect": "Deny" may apply (a Deny always
    wins). An Allow is read with applies, a Deny with may_apply: what this check cannot read never lets a token in."""
    found = statements(policy)
    allowed = any(statement.get("Effect") == "Allow" and applies(statement, claims) for statement in found)
    denied = any(statement.get("Effect") == "Deny" and may_apply(statement, claims) for statement in found)
    return allowed and not denied


def policy_problems(policy: dict[str, Any], subjects: tuple[str, ...]) -> list[str]:
    """What makes a role's trust policy wider than the subjects it is for. Empty means none.

    Every statement with "Effect": "Allow" whose `Principal` `Federated` is or includes PROVIDER_ARN is checked, and
    numbered from 1 among all statements. In this order:
    1. The audience: unless StringEquals holds token.actions.githubusercontent.com:aud with AWS_AUDIENCE as its only
       value, "statement <n>: the audience is not checked; require sts.amazonaws.com with StringEquals."
    2. The subject: when neither StringEquals nor StringLike holds token.actions.githubusercontent.com:sub,
       "statement <n>: the sub claim is not checked, so any repository on GitHub can use this role." Otherwise, for
       each of its values in order (StringEquals first):
       - with StringLike, a value holding * or ?: "statement <n>: sub <value> has a wildcard, so other
         repositories, branches or environments can match it."
       - any other value not in `subjects`: "statement <n>: sub <value> is not a subject this role is for."
    """
    problems: list[str] = []
    for number, statement in enumerate(statements(policy), start=1):
        if statement.get("Effect") != "Allow" or PROVIDER_ARN not in federated(statement):
            continue
        condition = statement.get("Condition") or {}
        equals, like = condition.get("StringEquals") or {}, condition.get("StringLike") or {}
        if as_list(equals.get(KEY_PREFIX + "aud")) != [AWS_AUDIENCE]:
            problems.append(
                f"statement {number}: the audience is not checked; require {AWS_AUDIENCE} with StringEquals."
            )
        sub = KEY_PREFIX + "sub"
        if sub not in equals and sub not in like:
            problems.append(
                f"statement {number}: the sub claim is not checked, so any repository on GitHub can use this role."
            )
        values = [("StringEquals", value) for value in as_list(equals.get(sub, []))]
        values += [("StringLike", value) for value in as_list(like.get(sub, []))]
        for operator, value in values:
            if operator == "StringLike" and ("*" in value or "?" in value):
                problems.append(
                    f"statement {number}: sub {value} has a wildcard, so other repositories, branches or "
                    "environments can match it."
                )
            elif value not in subjects:
                problems.append(f"statement {number}: sub {value} is not a subject this role is for.")
    return problems


def credential_matches(credential: dict[str, Any], claims: dict[str, Any]) -> bool:
    """True when a Microsoft Entra ID federated identity credential accepts a token with these claims.

    Every part must match exactly, with case counted and no wildcards: the credential's `issuer` is the token's
    `iss`, its `subject` is the token's `sub`, and the token's `aud` (one value or a list) includes one of the
    credential's `audiences`. This is a standard credential; a flexible one (in preview), which matches `sub` with
    wildcards, is not played here.
    """
    audiences = as_list(claims.get("aud"))
    return (
        credential.get("issuer") == claims.get("iss")
        and credential.get("subject") == claims.get("sub")
        and any(audience in audiences for audience in credential.get("audiences", []))
    )


def assume_role(token: str, keys: dict[str, Any], policy: dict[str, Any]) -> bool:
    """What AWS decides when a pipeline asks for the role with `token`: True only for a valid token whose claims the
    trust policy trusts."""
    try:
        return trusts(policy, read_token(token, keys))
    except TokenError:
        return False


if __name__ == "__main__":
    for file in ("trust-policy-pilot.json", "trust-policy.json"):
        print(f"{file}:")
        for line in policy_problems(load(file), (PRODUCTION,)) or ["No problems found."]:
            print(" ", line)
    claims = {"iss": GITHUB_ISSUER, "aud": AWS_AUDIENCE}
    for sub in (PRODUCTION, "repo:acme-law/intake:ref:refs/heads/main", "repo:acme-law/intake-tools:pull_request"):
        claims["sub"] = sub
        pilot, firm = trusts(load("trust-policy-pilot.json"), claims), trusts(load("trust-policy.json"), claims)
        print(f"{sub}: the pilot's role says {'yes' if pilot else 'no'}, the firm's {'yes' if firm else 'no'}.")
