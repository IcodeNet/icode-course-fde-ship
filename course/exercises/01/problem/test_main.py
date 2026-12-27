"""Tests for step 0.1. Text only: no Docker, no network and no cloud account."""

from main import (
    PILOT_DOCKERFILE,
    PILOT_DOCKERIGNORE,
    Instruction,
    dockerfile_problems,
    excludes_env,
    instructions,
    is_pinned,
)

ROOT = "the service may run as root: add a USER that is not root to the final stage."

# A Dockerfile with nothing wrong: a pinned base image, no secrets, .env kept out, every address, and a user.
GOOD = """\
FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
USER app
CMD ["uvicorn", "intake.app:app", "--host", "0.0.0.0", "--port", "8000"]
"""
IGNORE_ENV = ".env\n"

# instructions: a Dockerfile read as instructions.


def test_each_instruction_has_its_line_keyword_and_arguments():
    assert instructions("FROM python:3.12-slim\nWORKDIR /app\n") == [
        Instruction(1, "FROM", "python:3.12-slim"),
        Instruction(2, "WORKDIR", "/app"),
    ]


def test_comments_and_blank_lines_are_skipped_and_lines_still_count_from_one():
    text = "# the intake service\n\nFROM python:3.12-slim\n   # indented comment\nUSER app\n"
    assert instructions(text) == [Instruction(3, "FROM", "python:3.12-slim"), Instruction(5, "USER", "app")]


def test_a_keyword_is_read_in_capitals_whatever_its_case():
    assert instructions("from python:3.12-slim\nUser app\n") == [
        Instruction(1, "FROM", "python:3.12-slim"),
        Instruction(2, "USER", "app"),
    ]


def test_a_continued_instruction_is_one_instruction_on_the_line_it_starts():
    text = "FROM python:3.12-slim\nENV A=1 \\\n    B=2 \\\n    C=3\nUSER app\n"
    assert instructions(text) == [
        Instruction(1, "FROM", "python:3.12-slim"),
        Instruction(2, "ENV", "A=1 B=2 C=3"),
        Instruction(5, "USER", "app"),
    ]


def test_a_blank_line_inside_a_continued_instruction_is_skipped():
    text = "RUN pip install \\\n\n    fastapi\nUSER app\n"
    assert instructions(text) == [Instruction(1, "RUN", "pip install fastapi"), Instruction(4, "USER", "app")]


def test_a_comment_inside_a_continued_instruction_is_skipped():
    text = "RUN pip install \\\n    # the web framework\n    fastapi\n"
    assert instructions(text) == [Instruction(1, "RUN", "pip install fastapi")]


def test_a_tab_ends_the_keyword_too():
    assert instructions("FROM\tpython:latest\nENV\tPORT=8000\n") == [
        Instruction(1, "FROM", "python:latest"),
        Instruction(2, "ENV", "PORT=8000"),
    ]


def test_a_bare_keyword_has_empty_arguments():
    assert instructions("ENV\nARG\n") == [Instruction(1, "ENV", ""), Instruction(2, "ARG", "")]


def test_a_lone_backslash_at_the_end_is_no_instruction():
    assert instructions("FROM scratch\n\\") == [Instruction(1, "FROM", "scratch")]


def test_spaces_after_a_continuing_backslash_still_continue_the_line():
    assert instructions("ENV A=1 \\   \n    B=2\n") == [Instruction(1, "ENV", "A=1 B=2")]


def test_spaces_around_the_arguments_are_dropped():
    assert instructions("  WORKDIR    /app   \n") == [Instruction(1, "WORKDIR", "/app")]


def test_an_empty_file_has_no_instructions():
    assert instructions("") == []
    assert instructions("# nothing yet\n\n") == []


def test_a_continuation_on_the_last_line_still_counts():
    assert instructions("FROM scratch\nuser   app \\") == [
        Instruction(1, "FROM", "scratch"),
        Instruction(2, "USER", "app"),
    ]


def test_a_line_that_is_only_a_backslash_adds_nothing():
    assert instructions("RUN pip install \\\n    \\\n    fastapi\n") == [Instruction(1, "RUN", "pip install fastapi")]


# is_pinned: an image that names one version.


def test_a_tag_pins_an_image():
    assert is_pinned("python:3.12-slim")
    assert is_pinned("ghcr.io/acme-law/intake:1.4.0")


def test_no_tag_or_the_latest_tag_does_not_pin_an_image():
    assert not is_pinned("python")
    assert not is_pinned("python:latest")
    assert not is_pinned("ghcr.io/acme-law/intake:latest")


def test_a_digest_pins_an_image_even_with_latest():
    digest = "sha256:" + "0" * 64
    assert is_pinned(f"python@{digest}")
    assert is_pinned(f"python:latest@{digest}")


def test_a_stray_at_sign_is_not_a_digest():
    assert not is_pinned("python:latest@")


def test_an_empty_tag_or_a_malformed_digest_does_not_pin_an_image():
    assert not is_pinned("python:")
    assert not is_pinned("python@sha256:")
    assert not is_pinned("python@sha256:" + "0" * 63)
    assert not is_pinned("python@sha256:" + "G" * 64)
    assert not is_pinned("python@md5:" + "0" * 64)
    assert not is_pinned("python:Latest")
    assert not is_pinned("python:LATEST")


def test_a_registry_port_is_not_a_tag():
    assert not is_pinned("registry.acme-law.example:5000/python")
    assert is_pinned("registry.acme-law.example:5000/python:3.12-slim")


# excludes_env: does .dockerignore keep the .env file out of the image?


def test_no_dockerignore_keeps_nothing_out():
    assert not excludes_env(None)
    assert not excludes_env("")


def test_env_by_name_or_by_pattern_is_kept_out():
    for pattern in (".env", "/.env", "**/.env", ".env*", "*"):
        assert excludes_env(f"__pycache__\n{pattern}\n"), pattern


def test_spaces_around_a_pattern_are_dropped():
    assert excludes_env("  .env  \n")
    assert not excludes_env(".env\n  !.env\n")


def test_other_patterns_and_comments_do_not_keep_env_out():
    assert not excludes_env("# .env\n.venv\n.envrc\n*.pyc\n")


def test_the_last_matching_pattern_decides():
    assert not excludes_env(".env*\n!.env\n")
    assert excludes_env("!.env\n.env\n")


# dockerfile_problems: what the firm's IT team would refuse.


def test_a_good_dockerfile_has_no_problems():
    assert dockerfile_problems(GOOD, IGNORE_ENV) == []


def test_an_unpinned_base_image_is_named():
    text = GOOD.replace("python:3.12-slim", "python:latest")
    assert dockerfile_problems(text, IGNORE_ENV) == ["line 1: the base image python:latest is not pinned to a version."]
    text = GOOD.replace("python:3.12-slim", "python")
    assert dockerfile_problems(text, IGNORE_ENV) == ["line 1: the base image python is not pinned to a version."]


def test_an_earlier_stage_scratch_and_flags_are_not_unpinned_images():
    text = (
        "FROM --platform=linux/amd64 python:3.12-slim AS Build\n"
        "RUN pip wheel -r requirements.txt -w /wheels\n"
        "FROM BUILD\n"
        "FROM scratch AS empty\n"
        "FROM --platform=linux/amd64 python:3.12-slim\n"
        "USER app\n"
    )
    assert dockerfile_problems(text, IGNORE_ENV) == []


def test_a_stage_name_is_not_an_image_before_the_stage_exists():
    text = "FROM build\nFROM python:3.12-slim AS build\nUSER app\n"
    assert dockerfile_problems(text, IGNORE_ENV) == ["line 1: the base image build is not pinned to a version."]


def test_a_secret_in_env_is_named_once_per_name_and_ordinary_settings_are_not():
    text = GOOD.replace("WORKDIR /app\n", "WORKDIR /app\nENV PORT=8000 model_api_key=x DB_PASSWORD=y LOG_LEVEL=info\n")
    assert dockerfile_problems(text, IGNORE_ENV) == [
        "line 3: model_api_key is set in the image, where anyone who pulls it can read it.",
        "line 3: DB_PASSWORD is set in the image, where anyone who pulls it can read it.",
    ]


def test_a_single_secret_setting_or_a_bare_env_is_read():
    text = GOOD.replace("WORKDIR /app\n", "WORKDIR /app\nENV MODEL_API_KEY=x\nENV\nARG\n")
    assert dockerfile_problems(text, IGNORE_ENV) == [
        "line 3: MODEL_API_KEY is set in the image, where anyone who pulls it can read it."
    ]


def test_the_old_env_form_sets_one_name():
    text = GOOD.replace("WORKDIR /app\n", "WORKDIR /app\nENV CLIENT_SECRET some words that are not names\n")
    assert dockerfile_problems(text, IGNORE_ENV) == [
        "line 3: CLIENT_SECRET is set in the image, where anyone who pulls it can read it."
    ]
    text = GOOD.replace("WORKDIR /app\n", "WORKDIR /app\nENV GREETING hello API_KEY\n")
    assert dockerfile_problems(text, IGNORE_ENV) == []


def test_only_the_last_part_of_a_name_makes_it_a_secret():
    text = GOOD.replace("WORKDIR /app\n", "WORKDIR /app\nENV TOKEN_ISSUER=https://login.acme-law.example KEYS_URL=x\n")
    assert dockerfile_problems(text, IGNORE_ENV) == []


def test_a_secret_build_argument_is_named_with_its_own_reason():
    text = GOOD.replace("WORKDIR /app\n", "WORKDIR /app\nARG PIP_INDEX_TOKEN\nARG PYTHON_VERSION=3.12\n")
    assert dockerfile_problems(text, IGNORE_ENV) == [
        "line 3: PIP_INDEX_TOKEN is a build argument, which the image's history keeps; pass it as a build secret."
    ]


def test_copying_the_whole_folder_without_ignoring_env_is_named():
    assert dockerfile_problems(GOOD, None) == [
        "line 3: COPY . puts the .env file into the image; add .env to .dockerignore."
    ]
    assert dockerfile_problems(GOOD, ".env*\n!.env\n") == [
        "line 3: COPY . puts the .env file into the image; add .env to .dockerignore."
    ]


def test_add_flags_the_json_form_and_dot_slash_count_too():
    text = GOOD.replace("COPY . .", 'ADD --chown=app ./ /app\nCOPY [".", "/app"]')
    assert dockerfile_problems(text, None) == [
        "line 3: ADD . puts the .env file into the image; add .env to .dockerignore.",
        "line 4: COPY . puts the .env file into the image; add .env to .dockerignore.",
    ]


def test_flags_before_the_json_form_still_read_it_as_json():
    text = GOOD.replace("COPY . .", 'COPY --chown=1000:1000 [".", "/app"]\nADD --chown=app --chmod=644 ["./", "/app"]')
    assert dockerfile_problems(text, None) == [
        "line 3: COPY . puts the .env file into the image; add .env to .dockerignore.",
        "line 4: ADD . puts the .env file into the image; add .env to .dockerignore.",
    ]
    text = GOOD.replace("COPY . .", 'COPY --chown=1000:1000 ["requirements.txt", "."]')
    assert dockerfile_problems(text, None) == []
    text = GOOD.replace("FROM python:3.12-slim", "FROM\tpython:latest")
    assert dockerfile_problems(text, IGNORE_ENV) == ["line 1: the base image python:latest is not pinned to a version."]


def test_an_unmatched_quote_does_not_stop_the_review():
    text = GOOD.replace("WORKDIR /app\n", "WORKDIR /app\nCOPY it's-notes.txt .\n")
    assert dockerfile_problems(text, IGNORE_ENV) == []
    text = GOOD + "ENTRYPOINT echo it's ready && uvicorn intake.app:app --host 127.0.0.1\n"
    assert dockerfile_problems(text, IGNORE_ENV) == [
        "line 7: the service listens on 127.0.0.1, so nothing outside the container can reach it."
    ]


def test_copying_named_files_or_into_a_folder_called_dot_is_fine():
    text = GOOD.replace("COPY . .", "COPY requirements.txt intake/ .")
    assert dockerfile_problems(text, None) == []


def test_a_service_that_listens_only_inside_the_container_is_named():
    text = GOOD.replace('"0.0.0.0"', '"127.0.0.1"')
    assert dockerfile_problems(text, IGNORE_ENV) == [
        "line 6: the service listens on 127.0.0.1, so nothing outside the container can reach it."
    ]
    text = GOOD.replace('CMD ["uvicorn", "intake.app:app", "--host", "0.0.0.0", "--port", "8000"]', "")
    text += "ENTRYPOINT uvicorn intake.app:app --host=localhost\n"
    assert dockerfile_problems(text, IGNORE_ENV) == [
        "line 7: the service listens on localhost, so nothing outside the container can reach it."
    ]


def test_the_last_host_option_decides():
    text = GOOD.replace('"--host", "0.0.0.0"', '"--host=127.0.0.1", "--host", "0.0.0.0"')
    assert dockerfile_problems(text, IGNORE_ENV) == []
    text = GOOD.replace('"--host", "0.0.0.0", "--port", "8000"', '"--host=0.0.0.0", "--host", "localhost"')
    assert dockerfile_problems(text, IGNORE_ENV) == [
        "line 6: the service listens on localhost, so nothing outside the container can reach it."
    ]


DEFAULT_HOST = (
    "uvicorn listens on 127.0.0.1 unless --host says otherwise, so nothing outside the container can reach it."
)


def test_a_host_option_with_no_value_names_no_host():
    text = GOOD.replace('"--port", "8000"', '"--host"').replace('"--host", "0.0.0.0", ', "")
    assert dockerfile_problems(text, IGNORE_ENV) == [f"line 6: {DEFAULT_HOST}"]


def test_uvicorn_with_no_host_listens_on_its_default():
    text = GOOD.replace('"--host", "0.0.0.0", ', "")
    assert dockerfile_problems(text, IGNORE_ENV) == [f"line 6: {DEFAULT_HOST}"]
    text = GOOD.replace('CMD ["uvicorn", "intake.app:app", "--host", "0.0.0.0", "--port", "8000"]', "")
    text += "ENTRYPOINT /app/.venv/bin/uvicorn intake.app:app\n"
    assert dockerfile_problems(text, IGNORE_ENV) == [f"line 7: {DEFAULT_HOST}"]
    text = GOOD.replace('["uvicorn", "intake.app:app"', '["python", "-m", "uvicorn", "intake.app:app"')
    assert dockerfile_problems(text, IGNORE_ENV) == []


def test_another_program_with_no_host_is_not_read_as_uvicorn():
    text = GOOD.replace('CMD ["uvicorn", "intake.app:app", "--host", "0.0.0.0", "--port", "8000"]', "")
    for command in ('CMD ["python", "-m", "intake"]', "CMD ./uvicorn-wrapper.sh", "CMD ./bin/uvicornish intake"):
        assert dockerfile_problems(text + command + "\n", IGNORE_ENV) == [], command


def test_another_option_that_mentions_localhost_is_not_the_host():
    text = GOOD.replace('"--port", "8000"', '"--forwarded-allow-ips", "localhost"')
    assert dockerfile_problems(text, IGNORE_ENV) == []


def test_no_user_or_a_root_user_runs_as_root():
    assert dockerfile_problems(GOOD.replace("USER app\n", ""), IGNORE_ENV) == [ROOT]
    for user in ("root", "0", "0:0", "root:root"):
        assert dockerfile_problems(GOOD.replace("USER app", f"USER {user}"), IGNORE_ENV) == [ROOT], user


def test_a_stage_built_from_an_earlier_stage_starts_with_its_user():
    base = "FROM python:3.12-slim AS base\nUSER 1000\n"
    assert dockerfile_problems(base + "FROM base AS app\nCMD uvicorn intake.app:app --host 0.0.0.0\n", IGNORE_ENV) == []
    assert dockerfile_problems(base + "FROM Base\n", IGNORE_ENV) == []
    assert dockerfile_problems(base + "FROM base\nUSER root\n", IGNORE_ENV) == [ROOT]
    rooted = "FROM python:3.12-slim AS base\nUSER root\nFROM base\n"
    assert dockerfile_problems(rooted, IGNORE_ENV) == [ROOT]
    chain = base + "FROM base AS build\nUSER app\nFROM build\n"
    assert dockerfile_problems(chain, IGNORE_ENV) == []


def test_a_stage_built_from_an_image_starts_as_root_whatever_came_before():
    text = "FROM python:3.12-slim AS base\nUSER 1000\nFROM python:3.12-slim\n"
    assert dockerfile_problems(text, IGNORE_ENV) == [ROOT]


def test_an_empty_dockerfile_runs_as_root():
    assert dockerfile_problems("", None) == [ROOT]


def test_the_last_user_of_the_final_stage_decides():
    assert dockerfile_problems(GOOD.replace("USER app\n", "USER app\nUSER root\n"), IGNORE_ENV) == [ROOT]
    assert dockerfile_problems(GOOD.replace("USER app\n", "USER root\nUSER 1000:1000\n"), IGNORE_ENV) == []
    two_stages = "FROM python:3.12-slim AS build\nUSER app\nFROM python:3.12-slim\n"
    assert dockerfile_problems(two_stages, IGNORE_ENV) == [ROOT]


def test_the_pilots_dockerfile_has_six_problems_in_order():
    assert dockerfile_problems(PILOT_DOCKERFILE, PILOT_DOCKERIGNORE) == [
        "line 2: the base image python:latest is not pinned to a version.",
        "line 4: PIP_INDEX_TOKEN is a build argument, which the image's history keeps; pass it as a build secret.",
        "line 5: MODEL_API_KEY is set in the image, where anyone who pulls it can read it.",
        "line 7: COPY . puts the .env file into the image; add .env to .dockerignore.",
        "line 9: the service listens on 127.0.0.1, so nothing outside the container can reach it.",
        ROOT,
    ]
