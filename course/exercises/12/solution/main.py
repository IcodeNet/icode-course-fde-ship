"""Step 1.2: the intake service's settings, read from the environment and checked before it serves a request.

Everything here reads a mapping of environment variables: no network and no cloud account. Run it with
`python main.py`.
"""

import os
import re
from collections.abc import Mapping
from typing import Literal
from unittest import mock

from pydantic import HttpUrl, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError

# Every setting of the service is an environment variable that starts with this, such as INTAKE_REGION.
PREFIX = "INTAKE_"

# The cloud regions where the firm allows client data: Azure's UK South (London) and UK West (Cardiff), and AWS's
# eu-west-2 (London). Module 5 checks the infrastructure against the same list.
UK_REGIONS = frozenset({"uksouth", "ukwest", "eu-west-2"})


# The field that pydantic-settings could not parse, in its SettingsError: 'error parsing value for field "x" ...'.
UNPARSED_FIELD = re.compile(r'field "(\w+)"')


class Settings(BaseSettings):
    """The intake service's settings. Each field is read from INTAKE_<NAME>; one without a default is required."""

    # hide_input_in_errors: a ValidationError says what is wrong with a value, never the value itself, wherever it is
    # printed or logged.
    model_config = SettingsConfigDict(env_prefix=PREFIX, extra="ignore", hide_input_in_errors=True)

    environment: Literal["development", "staging", "production"]
    region: str
    database_url: SecretStr
    model_api_key: SecretStr
    model_host: HttpUrl
    allowed_origins: list[str] = []
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


class StartupError(Exception):
    """The service refuses to start. `lines` says why, one problem a line.

    A line never holds a value that was set: not one pydantic rejected, and not one the firm's rules refused, because
    a refused value is often a secret pasted into the wrong variable. A rule's line names the variable, and what is
    allowed, or the place of the value in a list.

    Raised `from None`, the refusal is printed without pydantic's error. Python still keeps that error as the
    refusal's `__context__`, so a tool that reports exceptions and ignores `__suppress_context__` could find it.
    """

    def __init__(self, lines: list[str]) -> None:
        super().__init__("\n".join(lines))
        self.lines = lines


def read_settings(environ: Mapping[str, str]) -> Settings:
    """Settings read from `environ` alone, as if it were the process's whole environment. No .env file is read.

    A list, such as INTAKE_ALLOWED_ORIGINS, is written as JSON: ["https://intake.acme-law.example"]. Text that is not
    JSON raises pydantic-settings' SettingsError, before any field is validated.
    """
    with mock.patch.dict(os.environ, dict(environ), clear=True):
        return Settings()  # type: ignore[call-arg]  # the fields come from the environment, not arguments


def unparsed_variable(error: SettingsError) -> str:
    """The variable whose value pydantic-settings could not parse, such as INTAKE_ALLOWED_ORIGINS."""
    found = UNPARSED_FIELD.search(str(error))
    return PREFIX + (found.group(1).upper() if found else "SETTINGS")


def setting_errors(error: ValidationError) -> list[str]:
    """One line per error in `error`, in its order: "<VARIABLE>: <message>".

    The variable is PREFIX and the field's name in capitals, such as INTAKE_DATABASE_URL: the name the IT team sets,
    not the field's name in the code. The field is the first part of the error's location (`loc`): an error inside a
    list, such as INTAKE_ALLOWED_ORIGINS='[1]', is at ("allowed_origins", 0). The message is pydantic's own (`msg`),
    except that a missing variable says "is not set". A line never holds the value that was set: a log is where
    secrets leak.
    """
    lines = []
    for item in error.errors():
        variable = PREFIX + str(item["loc"][0]).upper()
        message = "is not set" if item["type"] == "missing" else item["msg"]
        lines.append(f"{variable}: {message}")
    return lines


def rule_problems(settings: Settings) -> list[str]:
    """The firm's rules that depend on the environment, one line per broken rule, in this order. Empty means none.

    1. In staging and production, the region is one of UK_REGIONS:
       "INTAKE_REGION: is not a UK region (allowed: <UK_REGIONS in alphabetical order, joined by ', '>); Acme Law
       keeps client data in the UK."
    2. In production, no allowed origin is `*` (any website):
       "INTAKE_ALLOWED_ORIGINS: * lets any website call the service."
    3. In production, every other allowed origin starts with https://, one line per origin, in order, naming the
       origin by its place in the list, counting from 1: "INTAKE_ALLOWED_ORIGINS: origin <n> is not https."
    4. In production, the log level is not DEBUG, which logs requests in full:
       "INTAKE_LOG_LEVEL: DEBUG writes client data to the logs."
    5. Outside development, the model host is https:
       "INTAKE_MODEL_HOST: the model is called over http, so enquiries cross the network unencrypted."

    Development, on a laptop with invented data, has none of these rules.
    """
    problems: list[str] = []
    live = settings.environment != "development"
    production = settings.environment == "production"
    if live and settings.region not in UK_REGIONS:
        allowed = ", ".join(sorted(UK_REGIONS))
        problems.append(
            f"INTAKE_REGION: is not a UK region (allowed: {allowed}); Acme Law keeps client data in the UK."
        )
    if production:
        if "*" in settings.allowed_origins:
            problems.append("INTAKE_ALLOWED_ORIGINS: * lets any website call the service.")
        problems += [
            f"INTAKE_ALLOWED_ORIGINS: origin {number} is not https."
            for number, origin in enumerate(settings.allowed_origins, start=1)
            if origin != "*" and not origin.startswith("https://")
        ]
        if settings.log_level == "DEBUG":
            problems.append("INTAKE_LOG_LEVEL: DEBUG writes client data to the logs.")
    if live and settings.model_host.scheme != "https":
        problems.append("INTAKE_MODEL_HOST: the model is called over http, so enquiries cross the network unencrypted.")
    return problems


def startup(environ: Mapping[str, str]) -> Settings:
    """The settings the service starts with, or StartupError with every reason it must not start.

    Read the settings with read_settings.
    - A SettingsError (a list that is not JSON): raise StartupError(["<VARIABLE>: is not JSON; write a list such as
      [\"https://intake.acme-law.example\"]"]), with the variable that unparsed_variable names.
    - A ValidationError: raise StartupError(setting_errors(error)).
    Raise both `from None`. A start-up error is not caught, so Python prints it to the platform's logs with every
    exception it was raised from; the error from pydantic is left out of that chain, so nothing about the rejected
    values is printed but the lines.
    - Settings that validate, where rule_problems finds any: raise StartupError with those.
    All the problems of one kind are reported together, so the IT team fixes them in one go, not one restart at a
    time.
    """
    try:
        settings = read_settings(environ)
    except SettingsError as error:
        variable = unparsed_variable(error)
        raise StartupError(
            [f'{variable}: is not JSON; write a list such as ["https://intake.acme-law.example"]']
        ) from None
    except ValidationError as error:
        raise StartupError(setting_errors(error)) from None
    problems = rule_problems(settings)
    if problems:
        raise StartupError(problems)
    return settings


# The environment the pilot ran with in production, as the firm's IT team found it. Every value is invented.
PILOT_ENVIRONMENT = {
    "INTAKE_ENVIRONMENT": "production",
    "INTAKE_REGION": "us-east-1",
    "INTAKE_MODEL_API_KEY": "acme-pilot-not-a-real-key",
    "INTAKE_MODEL_HOST": "http://models.acme-law.example",
    "INTAKE_ALLOWED_ORIGINS": '["*"]',
    "INTAKE_LOG_LEVEL": "DEBUG",
}


if __name__ == "__main__":
    try:
        startup(PILOT_ENVIRONMENT)
    except StartupError as refused:
        print("The intake service refuses to start:")
        for line in refused.lines:
            print(" ", line)
