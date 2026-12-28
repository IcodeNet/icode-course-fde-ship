"""Tests for step 2.2. Every token is signed here, with a key made here, and checked against a key set held in memory:
no GitHub, no cloud and no network."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from main import (
    AWS_AUDIENCE,
    AZURE_AUDIENCE,
    GITHUB_ISSUER,
    PRODUCTION,
    PROVIDER_ARN,
    TokenError,
    assume_role,
    condition_holds,
    credential_matches,
    load,
    policy_problems,
    read_token,
    string_like,
    trusts,
)

GITHUB_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
KEYS = {"keys": [{**RSAAlgorithm.to_jwk(GITHUB_KEY.public_key(), as_dict=True), "kid": "github-1", "alg": "RS256"}]}
AUD = "token.actions.githubusercontent.com:aud"
SUB = "token.actions.githubusercontent.com:sub"
MAIN = "repo:acme-law/intake:ref:refs/heads/main"
WIDE = "has a wildcard, so other repositories, branches or environments can match it."


def claims(sub=PRODUCTION, aud=AWS_AUDIENCE, **more):
    return {"iss": GITHUB_ISSUER, "aud": aud, "sub": sub, **more}


def token(key=GITHUB_KEY, kid="github-1", lifetime=300, **settings):
    now = int(time.time())
    payload = {**claims(), "iat": now, "exp": now + lifetime, **settings}
    return jwt.encode(payload, key, algorithm="RS256", headers={"kid": kid})


def statement(condition, effect="Allow", federated=PROVIDER_ARN, action="sts:AssumeRoleWithWebIdentity"):
    return {"Effect": effect, "Principal": {"Federated": federated}, "Action": action, "Condition": condition}


def role(*found):
    return {"Version": "2012-10-17", "Statement": list(found)}


EXACT = {"StringEquals": {AUD: AWS_AUDIENCE, SUB: PRODUCTION}}


# read_token (given): the signature, the issuer and the times.


def test_a_token_signed_by_github_is_read():
    assert read_token(token(), KEYS)["sub"] == PRODUCTION


def test_a_token_signed_with_another_key_expired_or_from_another_issuer_is_refused():
    for bad in (token(key=OTHER_KEY), token(kid="other"), token(lifetime=-60), token(iss="https://login.example")):
        with pytest.raises(TokenError) as refused:
            read_token(bad, KEYS)
        assert bad not in str(refused.value)


# string_like: IAM's StringLike.


def test_a_star_matches_any_run_of_characters_and_a_question_mark_one():
    assert string_like("repo:acme-law/intake:*", "repo:acme-law/intake:ref:refs/heads/main")
    assert string_like("repo:acme-law/intake:*", "repo:acme-law/intake:")
    assert string_like("repo:acme-law/*", "repo:acme-law/intake-tools:pull_request")
    assert string_like("repo:acme-law/intake:environment:prod?", "repo:acme-law/intake:environment:prod1")
    assert not string_like("repo:acme-law/intake:environment:prod?", "repo:acme-law/intake:environment:prod")
    assert not string_like("repo:acme-law/intake:environment:prod?", "repo:acme-law/intake:environment:prod12")


def test_a_pattern_matches_the_whole_value_with_case_counted():
    assert string_like(PRODUCTION, PRODUCTION)
    assert not string_like("repo:acme-law/intake", "repo:acme-law/intake-tools:ref:refs/heads/main")
    assert not string_like("repo:acme-law/intake:*", "repo:acme-law/intake2:ref:refs/heads/main")
    assert not string_like("intake:*", "repo:acme-law/intake:ref:refs/heads/main")
    assert not string_like(PRODUCTION, PRODUCTION.upper())


def test_other_characters_match_only_themselves():
    assert not string_like("repo:acme.law/intake", "repo:acmeXlaw/intake")
    assert string_like("repo:acme.law/intake", "repo:acme.law/intake")
    assert string_like("a+b", "a+b") and not string_like("a+b", "aab")
    assert string_like("line*", "line\nbreak")


# condition_holds: every key of every operator.


def test_an_exact_condition_holds_only_for_its_subject_and_audience():
    assert condition_holds(EXACT, claims())
    assert not condition_holds(EXACT, claims(sub=MAIN))
    assert not condition_holds(EXACT, claims(aud="https://github.com/acme-law"))
    assert not condition_holds(EXACT, claims(sub=PRODUCTION + "-old"))


def test_any_value_of_a_key_may_match():
    condition = {"StringEquals": {SUB: [MAIN, PRODUCTION]}}
    assert condition_holds(condition, claims()) and condition_holds(condition, claims(sub=MAIN))
    assert not condition_holds(condition, claims(sub="repo:acme-law/intake:ref:refs/heads/dev"))


def test_string_equals_reads_a_star_as_a_star():
    condition = {"StringEquals": {SUB: "repo:acme-law/intake:*"}}
    assert not condition_holds(condition, claims(sub=MAIN))
    assert condition_holds(condition, claims(sub="repo:acme-law/intake:*"))


def test_every_operator_must_hold():
    condition = {"StringEquals": {AUD: AWS_AUDIENCE}, "StringLike": {SUB: "repo:acme-law/intake:environment:*"}}
    assert condition_holds(condition, claims())
    assert not condition_holds(condition, claims(sub=MAIN))
    assert not condition_holds(condition, claims(aud=AZURE_AUDIENCE))


def test_a_missing_claim_an_unknown_key_or_an_unknown_operator_does_not_hold():
    assert not condition_holds({"StringEquals": {"token.actions.githubusercontent.com:environment": "x"}}, claims())
    assert not condition_holds({"StringEquals": {"sub": PRODUCTION}}, claims())
    assert not condition_holds({"StringEquals": {"aws:sub": PRODUCTION}}, claims(**{"aws:sub": PRODUCTION}))
    assert not condition_holds({"StringNotEquals": {SUB: "repo:acme-law/other:pull_request"}}, claims())
    assert not condition_holds({"StringEqualsIgnoreCase": {SUB: PRODUCTION}}, claims())


def test_a_claim_that_is_not_text_does_not_hold():
    assert not condition_holds({"StringEquals": {AUD: AWS_AUDIENCE}}, claims(aud=[AWS_AUDIENCE]))
    assert not condition_holds({"StringLike": {AUD: "sts.*"}}, claims(aud=[AWS_AUDIENCE]))
    assert not condition_holds(
        {"StringLike": {"token.actions.githubusercontent.com:exp": "1*"}}, claims(exp=1900000000)
    )


def test_no_condition_holds_for_every_token():
    assert condition_holds({}, claims(sub="repo:someone-else/anything:pull_request"))


# trusts: an Allow that applies, and no Deny that applies.


def test_the_firms_role_trusts_only_the_production_environment():
    policy = load("trust-policy.json")
    assert trusts(policy, claims())
    for sub in (MAIN, "repo:acme-law/intake:pull_request", "repo:acme-law/intake-tools:environment:production"):
        assert not trusts(policy, claims(sub=sub)), sub
    assert not trusts(policy, claims(aud="https://github.com/acme-law"))


def test_the_pilots_role_trusts_every_repository_of_the_organisation():
    policy = load("trust-policy-pilot.json")
    for sub in (PRODUCTION, MAIN, "repo:acme-law/intake-tools:pull_request"):
        assert trusts(policy, claims(sub=sub)), sub
    assert trusts(policy, claims(sub=MAIN, aud="https://github.com/acme-law"))
    assert not trusts(policy, claims(sub="repo:acme-law-old/intake:pull_request"))


def test_a_statement_for_another_action_or_provider_does_not_count():
    assert not trusts(role(statement(EXACT, action="sts:AssumeRole")), claims())
    assert not trusts(
        role(statement(EXACT, federated="arn:aws:iam::000000000000:oidc-provider/other.example")), claims()
    )
    assert trusts(role(statement(EXACT, action=["sts:TagSession", "sts:AssumeRoleWithWebIdentity"])), claims())
    assert trusts(
        role(statement(EXACT, federated=["arn:aws:iam::000000000000:saml-provider/x", PROVIDER_ARN])), claims()
    )


def test_a_deny_that_applies_wins():
    deny = statement({"StringEquals": {SUB: PRODUCTION}}, effect="Deny")
    assert not trusts(role(statement(EXACT), deny), claims())
    other = statement({"StringEquals": {SUB: MAIN}}, effect="Deny")
    assert trusts(role(statement(EXACT), other), claims())
    assert not trusts(role(deny), claims())


def test_a_deny_the_check_cannot_read_refuses_the_token():
    allow = statement(EXACT)
    workflow = "acme-law/intake/.github/workflows/deploy.yml@refs/heads/main"
    unknown = statement({"StringNotEquals": {"token.actions.githubusercontent.com:job_workflow_ref": workflow}}, "Deny")
    assert not trusts(role(allow, unknown), claims())
    assert not trusts(role(allow, statement({}, "Deny", action="sts:*")), claims())
    assert not trusts(role(allow, statement({}, "Deny", action="*")), claims())
    everyone = {"Effect": "Deny", "Principal": "*", "Action": "sts:AssumeRoleWithWebIdentity"}
    assert not trusts(role(allow, everyone), claims())
    # A Deny the check can read, and that does not apply, still leaves the Allow standing.
    assert trusts(role(allow, statement({"StringEquals": {SUB: MAIN}}, "Deny", action="sts:*")), claims())
    assert trusts(role(allow, statement({}, "Deny", action="sts:AssumeRole")), claims())


def test_an_allow_for_everyone_is_not_read_as_github():
    everyone = {"Effect": "Allow", "Principal": "*", "Action": "sts:AssumeRoleWithWebIdentity", "Condition": EXACT}
    assert not trusts(role(everyone), claims())
    assert policy_problems(role(everyone), (PRODUCTION,)) == []


def test_a_statement_with_no_condition_trusts_every_github_token():
    assert trusts(
        role({"Effect": "Allow", "Principal": {"Federated": PROVIDER_ARN}, "Action": "sts:AssumeRoleWithWebIdentity"}),
        claims(sub="repo:x/y:pull_request"),
    )


def test_a_role_with_no_statements_trusts_nobody():
    assert not trusts({"Version": "2012-10-17"}, claims())


# assume_role (given): read the token, then ask the trust policy.


def test_a_real_round_trip_through_a_signed_token():
    policy = load("trust-policy.json")
    assert assume_role(token(), KEYS, policy)
    assert not assume_role(token(sub=MAIN), KEYS, policy)
    assert not assume_role(token(key=OTHER_KEY), KEYS, policy)
    assert not assume_role(token(aud="https://github.com/acme-law"), KEYS, policy)


# policy_problems: a trust policy no wider than the subjects the role is for.


def test_the_firms_policy_has_no_problems():
    assert policy_problems(load("trust-policy.json"), (PRODUCTION,)) == []


def test_the_pilots_policy_misses_the_audience_and_trusts_the_whole_organisation():
    assert policy_problems(load("trust-policy-pilot.json"), (PRODUCTION,)) == [
        "statement 1: the audience is not checked; require sts.amazonaws.com with StringEquals.",
        f"statement 1: sub repo:acme-law/* {WIDE}",
    ]


def test_the_audience_must_be_exactly_sts():
    for condition in (
        {"StringEquals": {SUB: PRODUCTION}},
        {"StringEquals": {SUB: PRODUCTION, AUD: [AWS_AUDIENCE, "https://github.com/acme-law"]}},
        {"StringEquals": {SUB: PRODUCTION}, "StringLike": {AUD: "sts.*"}},
        {"StringEquals": {SUB: PRODUCTION, AUD: AZURE_AUDIENCE}},
    ):
        assert policy_problems(role(statement(condition)), (PRODUCTION,)) == [
            "statement 1: the audience is not checked; require sts.amazonaws.com with StringEquals."
        ], condition
    listed = {"StringEquals": {SUB: PRODUCTION, AUD: [AWS_AUDIENCE]}}
    assert policy_problems(role(statement(listed)), (PRODUCTION,)) == []


def test_no_subject_is_any_repository_on_github():
    for condition in ({"StringEquals": {AUD: AWS_AUDIENCE}}, {}):
        found = policy_problems(role(statement(condition)), (PRODUCTION,))
        assert found[-1] == "statement 1: the sub claim is not checked, so any repository on GitHub can use this role."


def test_every_subject_value_is_checked_in_order():
    condition = {
        "StringEquals": {AUD: AWS_AUDIENCE, SUB: [PRODUCTION, MAIN, "repo:acme-law/intake:*"]},
        "StringLike": {SUB: ["repo:acme-law/intake:environment:prod?", PRODUCTION, "repo:acme-law/intake-tools:x"]},
    }
    assert policy_problems(role(statement(condition)), (PRODUCTION,)) == [
        f"statement 1: sub {MAIN} is not a subject this role is for.",
        "statement 1: sub repo:acme-law/intake:* is not a subject this role is for.",
        "statement 1: sub repo:acme-law/intake:environment:prod? has a wildcard, so other repositories, branches "
        "or environments can match it.",
        "statement 1: sub repo:acme-law/intake-tools:x is not a subject this role is for.",
    ]


def test_a_role_may_be_for_more_than_one_subject():
    condition = {"StringEquals": {AUD: AWS_AUDIENCE, SUB: [PRODUCTION, MAIN]}}
    assert policy_problems(role(statement(condition)), (PRODUCTION, MAIN)) == []


def test_only_allow_statements_for_github_are_checked_and_numbered_among_all():
    deny = statement({}, effect="Deny")
    other = statement({}, federated="arn:aws:iam::000000000000:oidc-provider/other.example")
    wide = statement({"StringEquals": {AUD: AWS_AUDIENCE}, "StringLike": {SUB: "repo:acme-law/*"}})
    listed = statement(EXACT, federated=[PROVIDER_ARN])
    assert policy_problems(role(deny, other, statement(EXACT), wide, listed), (PRODUCTION,)) == [
        f"statement 4: sub repo:acme-law/* {WIDE}"
    ]


# credential_matches: Azure's federated credentials match exactly.


def test_the_firms_azure_credential_matches_only_its_own_job():
    credential = load("federated-credential.json")
    assert credential_matches(credential, claims(aud=AZURE_AUDIENCE))
    assert credential_matches(credential, claims(aud=["https://github.com/acme-law", AZURE_AUDIENCE]))
    assert not credential_matches(credential, claims(aud=AWS_AUDIENCE))
    assert not credential_matches(credential, claims(aud=AZURE_AUDIENCE, sub=MAIN))
    assert not credential_matches(credential, claims(aud=AZURE_AUDIENCE, sub=PRODUCTION + "-old"))
    assert not credential_matches(credential, claims(aud=AZURE_AUDIENCE, sub=PRODUCTION[:-1]))
    assert not credential_matches(credential, claims(aud=AZURE_AUDIENCE, iss=GITHUB_ISSUER + "/"))


def test_an_azure_credential_has_no_wildcards():
    credential = {**load("federated-credential.json"), "subject": "repo:acme-law/intake:*"}
    assert not credential_matches(credential, claims(aud=AZURE_AUDIENCE, sub=MAIN))


def test_a_credential_with_no_audiences_matches_nothing():
    credential = {**load("federated-credential.json"), "audiences": []}
    assert not credential_matches(credential, claims(aud=AZURE_AUDIENCE))
