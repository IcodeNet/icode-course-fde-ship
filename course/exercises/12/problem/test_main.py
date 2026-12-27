"""Tests for step 1.2. Settings come from mappings made in each test: no network, no .env file, no cloud account."""

import traceback

import pytest
from pydantic import ValidationError

from main import (
    PILOT_ENVIRONMENT,
    Settings,
    StartupError,
    read_settings,
    rule_problems,
    setting_errors,
    startup,
)

# Every value here is invented. The key and the password are placeholders that only look like secrets.
GOOD = {
    "INTAKE_ENVIRONMENT": "production",
    "INTAKE_REGION": "uksouth",
    "INTAKE_DATABASE_URL": "postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example:5432/intake",
    "INTAKE_MODEL_API_KEY": "acme-test-not-a-real-key",
    "INTAKE_MODEL_HOST": "https://models.uk.acme-law.example",
    "INTAKE_ALLOWED_ORIGINS": '["https://intake.acme-law.example"]',
    "INTAKE_LOG_LEVEL": "INFO",
}
REGION_REFUSED = (
    "INTAKE_REGION: is not a UK region (allowed: eu-west-2, uksouth, ukwest); Acme Law keeps client data in the UK."
)
SECRETS = ("acme-demo-not-a-real-password", "acme-test-not-a-real-key", "acme-pilot-not-a-real-key")


def env(**changes):
    values = dict(GOOD)
    for name, value in changes.items():
        variable = "INTAKE_" + name.upper()
        if value is None:
            values.pop(variable)
        else:
            values[variable] = value
    return values


def refused(environ):
    try:
        startup(environ)
    except StartupError as refusal:
        assert str(refusal) == "\n".join(refusal.lines)
        return refusal.lines
    except Exception as other:  # anything else is a crash at start-up, not a refusal the IT team can read
        pytest.fail(f"startup raised {type(other).__name__}, not StartupError")
    pytest.fail("startup did not refuse")


def errors_for(environ):
    with pytest.raises(ValidationError) as caught:
        read_settings(environ)
    return setting_errors(caught.value)


# setting_errors: why the settings do not validate, in the names the IT team sets.


def test_a_missing_setting_names_its_variable():
    assert errors_for(env(database_url=None)) == ["INTAKE_DATABASE_URL: is not set"]


def test_every_missing_setting_is_named_in_order():
    assert errors_for({}) == [
        "INTAKE_ENVIRONMENT: is not set",
        "INTAKE_REGION: is not set",
        "INTAKE_DATABASE_URL: is not set",
        "INTAKE_MODEL_API_KEY: is not set",
        "INTAKE_MODEL_HOST: is not set",
    ]


def test_a_wrong_value_gets_pydantics_message_and_never_the_value():
    lines = errors_for(env(log_level="LOUD", model_host="models.acme-law.example", environment="prod"))
    assert lines == [
        "INTAKE_ENVIRONMENT: Input should be 'development', 'staging' or 'production'",
        "INTAKE_MODEL_HOST: Input should be a valid URL, relative URL without a base",
        "INTAKE_LOG_LEVEL: Input should be 'DEBUG', 'INFO', 'WARNING' or 'ERROR'",
    ]
    assert not any("LOUD" in line or "prod'" in line.split(":", 1)[0] for line in lines)


def test_a_rejected_secret_value_never_appears():
    environ = env(model_host="acme-test-not-a-real-key", database_url=None)
    lines = errors_for(environ)
    assert lines == [
        "INTAKE_DATABASE_URL: is not set",
        "INTAKE_MODEL_HOST: Input should be a valid URL, relative URL without a base",
    ]
    assert not any(secret in line for line in lines for secret in SECRETS)


def test_an_error_inside_a_list_names_the_lists_variable():
    assert errors_for(env(allowed_origins="[1]")) == ["INTAKE_ALLOWED_ORIGINS: Input should be a valid string"]


def test_a_name_without_the_prefix_is_not_read_and_case_does_not_matter():
    assert errors_for(env(region=None) | {"REGION": "uksouth"}) == ["INTAKE_REGION: is not set"]
    assert read_settings({name.lower(): value for name, value in GOOD.items()}).region == "uksouth"


# rule_problems: the firm's rules for each environment.


def test_good_production_settings_break_no_rule():
    assert rule_problems(read_settings(GOOD)) == []


def test_production_outside_the_uk_is_refused():
    assert rule_problems(read_settings(env(region="us-east-1"))) == [
        "INTAKE_REGION: is not a UK region (allowed: eu-west-2, uksouth, ukwest); Acme Law keeps client data in the UK."
    ]


def test_staging_must_be_in_the_uk_too_and_development_need_not():
    assert rule_problems(read_settings(env(environment="staging", region="westeurope"))) == [
        "INTAKE_REGION: is not a UK region (allowed: eu-west-2, uksouth, ukwest); Acme Law keeps client data in the UK."
    ]
    assert rule_problems(read_settings(env(environment="development", region="laptop"))) == []


@pytest.mark.parametrize("region", ["uksouth", "ukwest", "eu-west-2"])
def test_each_uk_region_is_allowed(region):
    assert rule_problems(read_settings(env(region=region))) == []


def test_any_origin_and_plain_http_origins_are_refused_in_production():
    origins = '["*", "http://intake.acme-law.example", "https://ok.acme-law.example", "intake.acme-law.example"]'
    assert rule_problems(read_settings(env(allowed_origins=origins))) == [
        "INTAKE_ALLOWED_ORIGINS: * lets any website call the service.",
        "INTAKE_ALLOWED_ORIGINS: origin 2 is not https.",
        "INTAKE_ALLOWED_ORIGINS: origin 4 is not https.",
    ]


def test_origins_and_debug_logs_are_allowed_in_staging():
    settings = read_settings(env(environment="staging", allowed_origins='["*"]', log_level="DEBUG"))
    assert rule_problems(settings) == []


def test_debug_logs_are_refused_in_production():
    assert rule_problems(read_settings(env(log_level="DEBUG"))) == [
        "INTAKE_LOG_LEVEL: DEBUG writes client data to the logs."
    ]


def test_a_plain_http_model_host_is_refused_outside_development():
    message = "INTAKE_MODEL_HOST: the model is called over http, so enquiries cross the network unencrypted."
    for environment in ("staging", "production"):
        settings = read_settings(env(environment=environment, model_host="http://models.uk.acme-law.example"))
        assert rule_problems(settings) == [message], environment
    settings = read_settings(env(environment="development", model_host="http://localhost:11434"))
    assert rule_problems(settings) == []


def test_every_broken_rule_is_reported_in_order():
    settings = read_settings(
        env(region="us-east-1", allowed_origins='["*"]', log_level="DEBUG", model_host="http://m.acme-law.example")
    )
    assert rule_problems(settings) == [
        REGION_REFUSED,
        "INTAKE_ALLOWED_ORIGINS: * lets any website call the service.",
        "INTAKE_LOG_LEVEL: DEBUG writes client data to the logs.",
        "INTAKE_MODEL_HOST: the model is called over http, so enquiries cross the network unencrypted.",
    ]


# startup: start with good settings, or refuse with every reason.


def test_good_settings_start_and_keep_secrets_hidden():
    settings = startup(GOOD)
    assert isinstance(settings, Settings) and settings.region == "uksouth"
    assert settings.allowed_origins == ["https://intake.acme-law.example"]
    assert settings.model_api_key.get_secret_value() == "acme-test-not-a-real-key"
    assert not any(secret in repr(settings) or secret in str(settings) for secret in SECRETS)


def test_defaults_fill_only_the_settings_that_have_one():
    settings = startup(env(allowed_origins=None, log_level=None))
    assert settings.allowed_origins == [] and settings.log_level == "INFO"


def test_invalid_settings_refuse_with_every_error_and_no_value():
    lines = refused(env(database_url=None, model_api_key=None))
    assert lines == ["INTAKE_DATABASE_URL: is not set", "INTAKE_MODEL_API_KEY: is not set"]


def test_a_refusal_leaves_pydantics_error_out_of_the_chain():
    for environ in (env(region=None), env(allowed_origins="https://intake.acme-law.example")):
        with pytest.raises(StartupError) as caught:
            startup(environ)
        assert caught.value.__cause__ is None and caught.value.__suppress_context__


def test_a_rejected_key_never_reaches_the_printed_traceback():
    fake_key = "sk-live-acme-fake-0000"  # short on purpose: an invented value shaped like a key
    for environ in (env(model_host=fake_key), env(model_host=fake_key, region=None), env(log_level=fake_key)):
        with pytest.raises(StartupError) as caught:
            startup(environ)
        printed = "".join(traceback.format_exception(caught.value))
        assert fake_key not in printed and "StartupError" in printed


def test_the_settings_hide_rejected_values_in_their_own_errors():
    with pytest.raises(ValidationError) as caught:
        read_settings(env(model_host="sk-live-acme-fake-0000"))
    assert "sk-live-acme" not in str(caught.value)


def test_broken_rules_refuse_too():
    assert refused(env(region="us-east-1")) == [
        "INTAKE_REGION: is not a UK region (allowed: eu-west-2, uksouth, ukwest); Acme Law keeps client data in the UK."
    ]


def test_a_list_that_is_not_json_is_named():
    lines = refused(env(allowed_origins="https://intake.acme-law.example"))
    assert lines == ['INTAKE_ALLOWED_ORIGINS: is not JSON; write a list such as ["https://intake.acme-law.example"]']


def test_a_refused_region_or_origin_is_never_repeated():
    pasted = "acme-pasted-not-a-real-key"
    lines = refused(env(region=pasted, allowed_origins=f'["{pasted}"]'))
    assert lines == [
        REGION_REFUSED,
        "INTAKE_ALLOWED_ORIGINS: origin 1 is not https.",
    ]
    assert not any(pasted in line for line in lines)


def test_the_pilots_environment_is_refused_without_repeating_its_key():
    lines = refused(PILOT_ENVIRONMENT)
    assert lines == ["INTAKE_DATABASE_URL: is not set"]
    fixed = dict(PILOT_ENVIRONMENT, INTAKE_DATABASE_URL=GOOD["INTAKE_DATABASE_URL"])
    lines = refused(fixed)
    assert len(lines) == 4 and lines[0].startswith("INTAKE_REGION: is not a UK region")
    assert not any(secret in line for line in lines for secret in SECRETS)
