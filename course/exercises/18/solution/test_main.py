"""Tests for step 1.5. Compose files read as data: no Docker, no network and no cloud account."""

import yaml

from main import compose_problems, environment_problems, load_compose, port_problems, published_host

EVERY = "is published on every network this computer is on; bind it to 127.0.0.1."


def stack(text):
    return yaml.safe_load(text)


# published_host: where a published port can be reached from.


def test_the_short_form_with_a_host_names_it():
    assert published_host("127.0.0.1:8000:8000") == "127.0.0.1"
    assert published_host("0.0.0.0:8000:8000") == "0.0.0.0"
    assert published_host("127.0.0.1:8000:8000/udp") == "127.0.0.1"


def test_the_short_form_without_a_host_is_every_address():
    for port in ("8000:8000", "8000", 8000, "8000-8010:8000-8010", "8000:8000/tcp"):
        assert published_host(port) is None, port


def test_an_ipv6_host_is_written_in_brackets():
    assert published_host("[::1]:8000:8000") == "::1"
    assert published_host("[2001:db8::5]:8000:8000/tcp") == "2001:db8::5"


def test_the_long_form_names_its_host_ip_or_none():
    assert published_host({"target": 8000, "published": "8000", "host_ip": "127.0.0.1"}) == "127.0.0.1"
    assert published_host({"target": 8000, "published": "8000"}) is None
    assert published_host({"target": 8000, "host_ip": ""}) is None


# port_problems: what other computers can reach.


def test_loopback_ports_are_fine():
    assert port_problems("db", ["127.0.0.1:5432:5432", "[::1]:5433:5432", {"target": 1, "host_ip": "127.0.0.1"}]) == []


def test_ports_on_every_address_or_another_address_are_named_as_written():
    ports = ["8000:8000", 5432, {"target": 4566, "published": "4566"}, "192.0.2.10:8080:8080"]
    assert port_problems("intake", ports) == [
        f"intake: port 8000:8000 {EVERY}",
        f"intake: port 5432 {EVERY}",
        f"intake: port target 4566 {EVERY}",
        "intake: port 192.0.2.10:8080:8080 is published on 192.0.2.10; bind it to 127.0.0.1.",
    ]


def test_no_ports_no_problems():
    assert port_problems("worker", []) == []


# environment_problems: secrets written into the file.


def test_a_written_secret_is_named_in_both_forms():
    message = "is written in the Compose file; use ${{{0}}} and keep the value out of the file."
    assert environment_problems("intake", {"MODEL_API_KEY": "acme", "LOG_LEVEL": "debug"}) == [
        "intake: MODEL_API_KEY " + message.format("MODEL_API_KEY")
    ]
    assert environment_problems("db", ["POSTGRES_PASSWORD=acme", "POSTGRES_USER=intake"]) == [
        "db: POSTGRES_PASSWORD " + message.format("POSTGRES_PASSWORD")
    ]


def test_references_names_alone_and_empty_values_write_nothing():
    environment = {"A_KEY": "${A_KEY}", "B_TOKEN": "${B_TOKEN:?set it}", "C_SECRET": None, "D_PASSWORD": ""}
    assert environment_problems("intake", environment) == []
    assert (
        environment_problems("intake", ["A_KEY", "B_TOKEN=${B_TOKEN?set it}", "C_SECRET=", "D_PASSWORD=$D_PASSWORD"])
        == []
    )


def test_a_password_in_a_url_is_a_secret_whatever_the_setting_is_called():
    environment = {
        "INTAKE_DATABASE_URL": "postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example/intake",
        "CACHE_URL": "redis://:acme-demo-not-a-real-password@cache.acme-law.example:6379/0",
        "SAFE_URL": "postgresql://intake:${DB_PASSWORD}@db/intake",
        "PLAIN_URL": "postgresql://intake@db/intake",
        "REF_URL": "${INTAKE_DATABASE_URL}",
    }
    assert [line.split(" is ")[0] for line in environment_problems("intake", environment)] == [
        "intake: INTAKE_DATABASE_URL",
        "intake: CACHE_URL",
    ]
    assert environment_problems(
        "intake", ["INTAKE_DATABASE_URL=postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example/intake"]
    ) == [
        "intake: INTAKE_DATABASE_URL is written in the Compose file; use ${INTAKE_DATABASE_URL} and keep the value out"
        " of the file."
    ]


def test_a_compose_reference_in_a_url_is_read_whole():
    environment = {
        "USER_REF": "postgresql://${DB_USER:?set it}:acme-demo-not-a-real-password@db.acme-law.example/intake",
        "SUFFIX": "postgresql://intake:${DB_PASSWORD:?set it}suffix@db.acme-law.example/intake",
        "DEFAULT": "postgresql://intake:${DB_PASSWORD:-acme-demo-not-a-real-password}@db.acme-law.example/intake",
        "BOTH_REFS": "postgresql://${DB_USER:?set it}:${DB_PASSWORD:?set it}@db.acme-law.example/intake",
        "ASKED": "postgresql://${DB_USER}:${DB_PASSWORD?set it}@db.acme-law.example/intake",
        "ESCAPED": "postgresql://intake$${x:acme-demo-not-a-real-password@db.acme-law.example/intake",
        "BARE": "postgresql://$DB_USER:acme-demo-not-a-real-password@db.acme-law.example/intake",
        "EMPTY": "postgresql://intake:@db.acme-law.example/intake",
    }
    assert [line.split(" is ")[0] for line in environment_problems("intake", environment)] == [
        "intake: USER_REF",
        "intake: SUFFIX",
        "intake: DEFAULT",
        "intake: ESCAPED",
        "intake: BARE",
    ]


def test_a_query_or_fragment_is_not_a_password_and_every_url_is_looked_at():
    environment = {
        "LOGIN_URL": "https://login.acme-law.example?next=intake:start@home",
        "HINT_URL": "https://login.acme-law.example:8443?login_hint=clerk@acme-law.example",
        "DOCS_URL": "https://docs.acme-law.example#user:pass@section",
        "BOTH_URLS": "postgresql://intake:${DB_PASSWORD}@db.acme-law.example/a"
        " postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example/b",
        "BOTH_SAFE": "postgresql://intake:${DB_PASSWORD}@db/a postgresql://intake:${DB_PASSWORD}@db/b",
    }
    assert [line.split(" is ")[0] for line in environment_problems("intake", environment)] == ["intake: BOTH_URLS"]


def test_a_default_or_text_around_a_reference_is_written():
    environment = {
        "POSTGRES_PASSWORD": "${POSTGRES_PASSWORD:-hunter2}",
        "AWS_SECRET_KEY": "${AWS_SECRET_KEY-test}",
        "SIGNING_KEY": "${SIGNING_KEY}suffix",
        "API_TOKEN": "prefix-$API_TOKEN",
    }
    assert [line.split(" is ")[0] for line in environment_problems("db", environment)] == [
        "db: POSTGRES_PASSWORD",
        "db: AWS_SECRET_KEY",
        "db: SIGNING_KEY",
        "db: API_TOKEN",
    ]


def test_only_the_last_part_of_a_name_and_any_case_counts():
    environment = {"TOKEN_ISSUER": "https://login.acme-law.example", "signing_key": "acme", "KEYS": "a,b"}
    assert environment_problems("intake", environment) == [
        "intake: signing_key is written in the Compose file; use ${signing_key} and keep the value out of the file."
    ]


def test_a_number_or_a_value_with_an_equals_sign_is_still_written():
    assert len(environment_problems("x", {"PIN_PASSWORD": 1234})) == 1
    assert environment_problems("x", ["SIGNING_KEY=a=b"]) == [
        "x: SIGNING_KEY is written in the Compose file; use ${SIGNING_KEY} and keep the value out of the file."
    ]


# compose_problems: the whole file.


def test_the_course_stack_has_no_problems():
    assert compose_problems(load_compose("compose.yml")) == []


def test_the_pilots_stack_has_six_problems_in_order():
    assert compose_problems(load_compose("compose-pilot.yml")) == [
        f"intake: port 8000:8000 {EVERY}",
        "intake: INTAKE_MODEL_API_KEY is written in the Compose file; use ${INTAKE_MODEL_API_KEY} and keep the value"
        " out of the file.",
        "intake waits for db with service_started, not until it is ready: use condition: service_healthy.",
        "db: image postgres:latest is not pinned to a version.",
        f"db: port 5432 {EVERY}",
        "db: POSTGRES_PASSWORD is written in the Compose file; use ${POSTGRES_PASSWORD} and keep the value out of the"
        " file.",
    ]


def test_an_image_needs_a_tag_that_is_not_latest_and_a_port_is_not_a_tag():
    text = """
services:
  a: {image: postgres}
  b: {image: "registry.acme-law.example:5000/postgres"}
  c: {image: "registry.acme-law.example:5000/postgres:17.6"}
  d: {build: .}
  e: {image: "postgres:latest"}
"""
    assert compose_problems(stack(text)) == [
        "a: image postgres is not pinned to a version.",
        "b: image registry.acme-law.example:5000/postgres is not pinned to a version.",
        "e: image postgres:latest is not pinned to a version.",
    ]


def test_a_dependency_must_be_waited_for_and_must_have_a_healthcheck():
    text = """
services:
  intake:
    build: .
    depends_on:
      db: {condition: service_healthy}
      cache: {condition: service_started}
      queue:
      store: {condition: service_healthy}
      job: {condition: service_completed_successfully}
  db: {image: "postgres:17.6", healthcheck: {test: ["CMD-SHELL", "pg_isready"]}}
  cache: {image: "redis:8.2"}
  queue: {image: "rabbitmq:4.1"}
  store: {image: "localstack/localstack:4.9"}
  job: {image: "acme-law/migrate:1.0.0"}
"""
    assert compose_problems(stack(text)) == [
        "intake waits for cache with service_started, not until it is ready: use condition: service_healthy.",
        "intake waits for queue with service_started, not until it is ready: use condition: service_healthy.",
        "store has no healthcheck, so Compose cannot start intake.",
    ]
    assert compose_problems(stack("services:\n  a:\n    depends_on: {b: {restart: true}}\n  b: {build: .}\n")) == [
        "a waits for b with service_started, not until it is ready: use condition: service_healthy."
    ]


def test_a_dependency_that_is_not_in_the_file_has_no_healthcheck():
    text = "services:\n  intake:\n    depends_on: {db: {condition: service_healthy}}\n"
    assert compose_problems(stack(text)) == ["db has no healthcheck, so Compose cannot start intake."]


def test_a_disabled_healthcheck_is_no_healthcheck():
    for check in ("{disable: true}", '{test: ["NONE"]}', "{test: NONE}"):
        text = "services:\n  intake:\n    depends_on: {db: {condition: service_healthy}}\n"
        text += f"  db: {{healthcheck: {check}}}\n"
        assert compose_problems(stack(text)) == ["db has no healthcheck, so Compose cannot start intake."], check
    text = "services:\n  a:\n    depends_on: {b: {condition: service_healthy}}\n"
    text += "  b: {healthcheck: {disable: false, test: [CMD, true]}}\n"
    assert compose_problems(stack(text)) == []


def test_a_one_shot_job_is_waited_for_until_it_completes():
    text = "services:\n  intake:\n    depends_on: {migrate: {condition: service_completed_successfully}}\n"
    text += "  migrate: {build: .}\n"
    assert compose_problems(stack(text)) == []


def test_an_empty_file_or_service_has_no_problems():
    assert compose_problems({}) == []
    assert compose_problems(stack("services:\n  worker:\n    build: .\n")) == []
