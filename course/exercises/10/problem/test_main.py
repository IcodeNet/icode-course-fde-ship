"""Tests for step 1.1. Text and recorded files only: no Docker, no network and no cloud account."""

import pytest
from pydantic import ValidationError
from review import dockerfile_problems, excludes_env, instructions

from main import INTAKE, ImageSpec, image_problems, load_inspect, render_dockerfile, render_dockerignore

DIGEST = "sha256:" + "4f" * 32
EXPECTED = (
    f"FROM python:3.12-slim@{DIGEST} AS build\n"
    "WORKDIR /app\n"
    "COPY requirements.lock .\n"
    "RUN pip install --no-cache-dir --require-hashes --target /app/packages -r requirements.lock\n"
    f"FROM python:3.12-slim@{DIGEST}\n"
    "RUN useradd --system --uid 10001 --no-create-home app\n"
    "RUN python -m pip uninstall --yes pip\n"
    "WORKDIR /app\n"
    "COPY --from=build /app/packages /app/packages\n"
    "COPY intake/ intake/\n"
    "ENV PYTHONPATH=/app/packages PYTHONUNBUFFERED=1\n"
    "USER 10001\n"
    "EXPOSE 8000\n"
    'CMD ["python", "-m", "uvicorn", "intake.app:app", "--host", "0.0.0.0", "--port", "8000"]\n'
)


def final_stage(text):
    found = instructions(text)
    last = max(index for index, instruction in enumerate(found) if instruction.keyword == "FROM")
    return found[last:]


# render_dockerfile: the Dockerfile the IT team accepts.


def test_the_intake_dockerfile_is_exactly_the_documented_one():
    assert render_dockerfile(INTAKE) == EXPECTED


def test_step_0_1s_review_finds_nothing_wrong_with_it():
    assert dockerfile_problems(render_dockerfile(INTAKE), render_dockerignore()) == []


def test_both_stages_start_from_the_base_pinned_by_its_digest():
    spec = INTAKE.model_copy(update={"base": "python:3.13-slim", "digest": "sha256:" + "0a" * 32})
    froms = [i.arguments for i in instructions(render_dockerfile(spec)) if i.keyword == "FROM"]
    assert froms == [f"python:3.13-slim@sha256:{'0a' * 32} AS build", f"python:3.13-slim@sha256:{'0a' * 32}"]


def test_the_lock_file_stays_behind_and_the_base_images_pip_is_removed():
    final = final_stage(render_dockerfile(INTAKE))
    runs = [i.arguments for i in final if i.keyword == "RUN"]
    assert [run for run in runs if "pip" in run] == ["python -m pip uninstall --yes pip"]
    assert not any("requirements.lock" in i.arguments for i in final)
    user = next(n for n, i in enumerate(final) if i.keyword == "USER")
    removal = next(n for n, i in enumerate(final) if "pip uninstall" in i.arguments)
    assert removal < user  # only root can remove it


def test_the_user_exists_before_the_files_and_the_code_belongs_to_root():
    final = [i.keyword + " " + i.arguments for i in final_stage(render_dockerfile(INTAKE))]
    useradd = next(n for n, line in enumerate(final) if "useradd" in line)
    copies = [n for n, line in enumerate(final) if line.startswith("COPY")]
    assert copies and useradd < min(copies)
    assert not any("--chown" in line for line in final)
    assert final.index("USER 10001") > max(copies)


def test_the_spec_decides_the_user_the_port_the_app_and_the_lock():
    spec = ImageSpec(
        base="python:3.12-slim", digest=DIGEST, uid=20002, port=8080, app="intake.web:api", lock="uv.lock.txt"
    )
    text = render_dockerfile(spec)
    assert "RUN useradd --system --uid 20002 --no-create-home app\n" in text
    assert "COPY uv.lock.txt .\n" in text and "-r uv.lock.txt\n" in text
    assert "USER 20002\nEXPOSE 8080\n" in text
    assert text.endswith('CMD ["python", "-m", "uvicorn", "intake.web:api", "--host", "0.0.0.0", "--port", "8080"]\n')
    assert dockerfile_problems(text, render_dockerignore()) == []


@pytest.mark.parametrize(
    "change",
    [
        {"uid": 0},
        {"uid": 999},
        {"port": 80},
        {"digest": "sha256:short"},
        {"digest": "xx sha256:" + "4f" * 32 + " yy"},
        {"digest": "prefix" + "sha256:" + "4f" * 32},
        {"digest": "sha256:" + "4f" * 32 + "\nUSER root"},
        {"base": "python"},
        {"base": "python:latest"},
        {"base": "python:latest extra"},
        {"app": "intake.app"},
    ],
)
def test_a_spec_that_cannot_be_right_is_refused(change):
    with pytest.raises(ValidationError):
        ImageSpec(**{**INTAKE.model_dump(), **change})


# render_dockerignore: what stays out of every image.


def test_the_dockerignore_keeps_env_out_and_lets_the_example_in():
    text = render_dockerignore()
    assert text == ".env\n.env.*\n!.env.example\n.git\n.github\n.venv\n__pycache__\ntests\n"
    assert excludes_env(text)


def test_extra_lines_come_after_and_once():
    text = render_dockerignore(("docs", ".git", "*.md", "docs"))
    assert text.endswith("tests\ndocs\n*.md\n")
    assert text.count(".git\n") == 1


def test_an_extra_line_cannot_let_env_back_in():
    for line in (
        "!.env",
        "!/.env",
        "!**/.env",
        "!.env*",
        "!*",
        "!.env.production",
        "!.env.local",
        "!.e*",
        "!.e?v",
        "!*.production",
    ):
        text = render_dockerignore((line, "docs"))
        assert excludes_env(text), line
        assert text.splitlines()[:3] == [".env", ".env.*", "!.env.example"]
        assert line not in text.splitlines() and text.endswith("tests\ndocs\n"), line


def test_spaces_around_an_extra_line_are_dropped_before_it_is_checked():
    for line in (" !.env", "!.env ", "\t!.env.production", "  !*  "):
        text = render_dockerignore((line,))
        assert excludes_env(text) and text.endswith("tests\n"), repr(line)
    assert render_dockerignore(("  docs ", "docs", "   ", "")).endswith("tests\ndocs\n")


def test_an_extra_line_that_lets_other_files_in_or_keeps_more_out_is_kept():
    assert render_dockerignore(("docs", "!docs/README.md")).endswith("docs\n!docs/README.md\n")
    assert render_dockerignore((".envrc", "*.env")).endswith("tests\n.envrc\n*.env\n")


# image_problems: the built image, read from docker image inspect.


def test_the_built_intake_image_has_no_problems():
    assert image_problems(load_inspect("image-intake.json"), INTAKE, budget_mb=250) == []


def test_the_pilots_image_has_four_problems_in_order():
    assert image_problems(load_inspect("image-pilot.json"), INTAKE, budget_mb=250) == [
        "the image is 1185 MB, over the budget of 250 MB.",
        "the image runs as root: Config.User is not set.",
        "the image holds MODEL_API_KEY in its environment.",
        "the image does not expose 8000/tcp.",
    ]


def image(**config):
    base = {"User": "10001", "Env": [], "ExposedPorts": {"8000/tcp": {}}}
    return [{"Size": 100_000_000, "Config": {**base, **config}}]


def test_the_budget_is_in_millions_of_bytes_and_the_size_is_rounded():
    assert image_problems(image(), INTAKE, budget_mb=100) == []
    over = [{"Size": 100_000_001, "Config": image()[0]["Config"]}]
    assert image_problems(over, INTAKE, budget_mb=100) == ["the image is 101 MB, over the budget of 100 MB."]
    big = [{"Size": 250_600_000, "Config": image()[0]["Config"]}]
    assert image_problems(big, INTAKE, budget_mb=200) == ["the image is 251 MB, over the budget of 200 MB."]
    small = [{"Size": 3_000_001, "Config": image()[0]["Config"]}]
    assert image_problems(small, INTAKE, budget_mb=1) == ["the image is 4 MB, over the budget of 1 MB."]
    exact = [{"Size": 3_000_000, "Config": image()[0]["Config"]}]
    assert image_problems(exact, INTAKE, budget_mb=1) == ["the image is 3 MB, over the budget of 1 MB."]


@pytest.mark.parametrize("user", ["", "root", "0", "0:0", "root:app"])
def test_root_in_any_form_is_named(user):
    assert image_problems(image(User=user), INTAKE, budget_mb=100) == [
        f"the image runs as root: Config.User is {user or 'not set'}."
    ]


def test_a_missing_config_or_user_is_root():
    assert image_problems([{"Size": 1, "Config": None}], INTAKE, budget_mb=100) == [
        "the image runs as root: Config.User is not set.",
        "the image does not expose 8000/tcp.",
    ]


def test_another_user_is_named_and_a_group_is_allowed():
    assert image_problems(image(User="app"), INTAKE, budget_mb=100) == ["the image runs as app, not 10001."]
    assert image_problems(image(User="10001:10001"), INTAKE, budget_mb=100) == []


def test_secret_settings_are_named_without_their_values():
    env = ["PATH=/usr/bin", "db_password=acme", "TOKEN_ISSUER=https://login.acme-law.example", "SIGNING_KEY=x=y"]
    problems = image_problems(image(Env=env), INTAKE, budget_mb=100)
    assert problems == [
        "the image holds db_password in its environment.",
        "the image holds SIGNING_KEY in its environment.",
    ]
    assert not any("acme" in line or "x=y" in line for line in problems)


def test_a_password_in_a_url_is_named_whatever_the_setting_is_called():
    env = [
        "INTAKE_DATABASE_URL=postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example/intake",
        "INTAKE_CACHE_URL=redis://cache.acme-law.example:6379/0",
        "LOGIN_URL=https://login.acme-law.example?next=intake:start@home",
    ]
    problems = image_problems(image(Env=env), INTAKE, budget_mb=100)
    assert problems == ["the image holds INTAKE_DATABASE_URL in its environment."]
    assert not any("acme-demo" in line for line in problems)


def test_the_exposed_port_is_the_specs():
    assert image_problems(image(ExposedPorts={"8080/tcp": {}}), INTAKE, budget_mb=100) == [
        "the image does not expose 8000/tcp."
    ]
    assert image_problems(image(ExposedPorts={"8000/udp": {}}), INTAKE, budget_mb=100) == [
        "the image does not expose 8000/tcp."
    ]


def test_an_inspect_with_no_image_or_two_is_refused():
    with pytest.raises(ValueError):
        image_problems([], INTAKE, budget_mb=100)
    with pytest.raises(ValueError):
        image_problems(image() + image(), INTAKE, budget_mb=100)
