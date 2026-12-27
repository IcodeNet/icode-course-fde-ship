"""Tests for step 0.2. Text only: no git, no network and no cloud account. Every secret here is made up."""

from main import Finding, find_secrets, is_placeholder, load_pilot, review

FIX = "change it at the service that issued it, then remove it from the file."
ENV_FILE = (
    "a .env file is committed; change every value in it at the service that issued it, then delete the file and add "
    ".env to .gitignore."
)
KEY_ID = "AKIAIOSFODNN7EXAMPLE"  # the example key ID from AWS's own documentation
URL = "postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example:5432/intake"

# is_placeholder: a value that stands in for a secret.


def test_empty_values_are_placeholders():
    for value in ("", "   ", '""', "''", ' " " '):
        assert is_placeholder(value), repr(value)


def test_angle_brackets_and_references_are_placeholders():
    for value in ("<your model API key>", '"<password>"', "${MODEL_API_KEY}", "${{ secrets.MODEL_API_KEY }}", "'${X}'"):
        assert is_placeholder(value), value


def test_a_real_looking_value_is_not_a_placeholder():
    for value in (
        "acme-pilot-not-a-real-key",
        '"acme"',
        "<half",
        "half>",
        "$MODEL_API_KEY",
        "x",
        '"',
        "'a\"",
        "\"<key>'",
    ):
        assert not is_placeholder(value), value


def test_only_quotes_are_taken_off():
    assert not is_placeholder("x<key>x")
    assert not is_placeholder("a${X}a")


def test_only_one_pair_of_matching_quotes_is_taken_off():
    assert not is_placeholder("\"'<key>'\"x")
    assert is_placeholder("\"'<key>'\"") is False
    assert is_placeholder('"<key>"')


# find_secrets: the secrets in one file.


def test_a_clean_file_has_no_findings():
    assert find_secrets("intake/app.py", "import os\n\nPORT = 8000\n") == []


def test_an_aws_key_id_is_found_on_its_line():
    text = f"name: deploy\nenv:\n  AWS_ACCESS_KEY_ID: {KEY_ID}\n"
    assert find_secrets("deploy.yml", text) == [Finding("deploy.yml", 3, "aws-key-id")]


def test_a_temporary_aws_key_id_counts_and_a_lookalike_does_not():
    assert find_secrets("a.txt", "ASIAIOSFODNN7EXAMPLE") == [Finding("a.txt", 1, "aws-key-id")]
    assert find_secrets("a.txt", "AKIAIOSFODNN7EXAMPLEX AKIA1234") == []


def test_two_key_ids_on_one_line_are_one_finding():
    assert find_secrets("a.txt", f"{KEY_ID} {KEY_ID}") == [Finding("a.txt", 1, "aws-key-id")]


def test_a_password_in_a_url_is_found_and_a_placeholder_password_is_not():
    assert find_secrets("a.py", f'url = connect("{URL}")') == [Finding("a.py", 1, "url-password")]
    assert find_secrets("a.py", 'connect("postgresql://intake:<password>@db.acme-law.example/intake")') == []
    assert find_secrets("a.py", 'connect("postgresql://intake:${DB_PASSWORD}@db.acme-law.example/intake")') == []
    assert find_secrets("a.py", 'connect("postgresql://intake@db.acme-law.example/intake")') == []


def test_a_password_with_no_user_name_is_found():
    assert find_secrets(
        "a.env.txt", "CACHE_URL=redis://:acme-demo-not-a-real-password@cache.acme-law.example:6379"
    ) == [Finding("a.env.txt", 1, "url-password")]
    assert find_secrets("a.env.txt", "CACHE_URL=redis://cache.acme-law.example:6379/0") == []


def test_a_query_or_a_fragment_holds_no_password():
    assert find_secrets("a.md", "See https://login.acme-law.example?next=intake:start@home for the sign-in page.") == []
    assert find_secrets("a.md", "See https://docs.acme-law.example#user:pass@section for the guide.") == []
    assert find_secrets("a.py", f'connect("{URL}?sslmode=require")') == [Finding("a.py", 1, "url-password")]


def test_the_env_file_finding_says_change_the_values_before_deleting_the_file():
    line = review({".env": ""})[0]
    assert line.index("change every value") < line.index("delete the file")


def test_one_real_password_among_placeholders_is_found_once():
    line = f"primary=postgresql://a:<password>@db.example replica={URL} {URL}"
    assert find_secrets("a.txt", line) == [Finding("a.txt", 1, "url-password")]


def test_a_secret_setting_is_found_with_its_name_in_every_form():
    lines = [
        "MODEL_API_KEY=acme-pilot-not-a-real-key",
        "export DB_PASSWORD='acme-pilot'",
        "client_secret: acme-pilot",
        'FALLBACK_API_KEY = "acme fallback key"',
        '    "SIGNING_KEY": "acme pilot key" ,',
        "SESSION_SECRET=acme-pilot   ",
        "  REFRESH_TOKEN:acme-pilot",
    ]
    assert find_secrets("mixed.txt", "\n".join(lines)) == [
        Finding("mixed.txt", 1, "secret-setting", "MODEL_API_KEY"),
        Finding("mixed.txt", 2, "secret-setting", "DB_PASSWORD"),
        Finding("mixed.txt", 3, "secret-setting", "client_secret"),
        Finding("mixed.txt", 4, "secret-setting", "FALLBACK_API_KEY"),
        Finding("mixed.txt", 5, "secret-setting", "SIGNING_KEY"),
        Finding("mixed.txt", 6, "secret-setting", "SESSION_SECRET"),
        Finding("mixed.txt", 7, "secret-setting", "REFRESH_TOKEN"),
    ]


def test_spaces_after_the_trailing_comma_are_dropped_too():
    text = '    "SIGNING_KEY": "acme pilot key",   \n    "OTHER_KEY": "",   \n'
    assert find_secrets("config.json", text) == [Finding("config.json", 1, "secret-setting", "SIGNING_KEY")]


def test_in_python_only_a_quoted_value_is_a_literal():
    text = 'API_KEY = settings.api_key\nMODEL_API_KEY = SECRET\nSIGNING_KEY = "acme-pilot"\n'
    assert find_secrets("intake/config.py", text) == [Finding("intake/config.py", 3, "secret-setting", "SIGNING_KEY")]
    assert find_secrets("intake/config.txt", "API_KEY = settings.api_key\n") == [
        Finding("intake/config.txt", 1, "secret-setting", "API_KEY")
    ]


def test_a_typed_python_field_with_a_default_is_read():
    text = 'class Settings(BaseSettings):\n    model_api_key: str = "acme-pilot"\n'
    text += "    db_password: SecretStr | None = None\n"
    text += '    region: str = "eu-west-2"\n'
    assert find_secrets("intake/settings.py", text) == [
        Finding("intake/settings.py", 2, "secret-setting", "model_api_key")
    ]


def test_a_compose_list_entry_is_read():
    text = "    environment:\n      - MODEL_API_KEY=acme-pilot\n      - LOG_LEVEL=info\n"
    text += "      - DB_PASSWORD=${DB_PASSWORD}\n"
    assert find_secrets("docker-compose.yml", text) == [
        Finding("docker-compose.yml", 2, "secret-setting", "MODEL_API_KEY")
    ]


def test_an_inline_comment_is_not_part_of_the_value():
    text = "MODEL_API_KEY=acme-pilot # the pilot's key\nAPI_KEY= # set in the secret store\n"
    text += 'X_TOKEN="acme pilot"  # note\n'
    assert find_secrets("config.env.txt", text) == [
        Finding("config.env.txt", 1, "secret-setting", "MODEL_API_KEY"),
        Finding("config.env.txt", 3, "secret-setting", "X_TOKEN"),
    ]


def test_code_that_reads_a_secret_is_not_a_secret():
    text = 'MODEL_API_KEY = os.environ["MODEL_API_KEY"]\nAPI_KEY = os.getenv("API_KEY")\nDB_PASSWORD = read secret\n'
    text += 'X_KEY="half quoted\nY_KEY=a b a\nZ_KEY=""\n'
    assert find_secrets("settings.py", text) == []


def test_placeholders_and_settings_that_are_not_secrets_are_not_found():
    text = "MODEL_API_KEY=\nMODEL_API_KEY=<your key>\nMODEL_API_KEY: ${{ secrets.MODEL_API_KEY }}\n"
    text += "TOKEN_ISSUER=https://login.acme-law.example\nLOG_LEVEL=debug\nKEYS=a,b\n"
    assert find_secrets("config.env.example", text) == []


def test_a_line_can_hold_more_than_one_kind_of_secret_in_rule_order():
    text = f"DB_PASSWORD={KEY_ID}\nX=1\nCACHE_TOKEN={URL}\n"
    assert find_secrets("a.env.txt", text) == [
        Finding("a.env.txt", 1, "aws-key-id"),
        Finding("a.env.txt", 1, "secret-setting", "DB_PASSWORD"),
        Finding("a.env.txt", 3, "url-password"),
        Finding("a.env.txt", 3, "secret-setting", "CACHE_TOKEN"),
    ]


def test_a_committed_env_file_is_a_finding_for_the_whole_file_first():
    assert find_secrets(".env", "LOG_LEVEL=debug\nMODEL_API_KEY=acme") == [
        Finding(".env", 0, "env-file"),
        Finding(".env", 2, "secret-setting", "MODEL_API_KEY"),
    ]
    assert find_secrets("deploy/.env.production", "") == [Finding("deploy/.env.production", 0, "env-file")]


def test_the_example_file_and_other_names_are_not_env_files():
    for path in (
        ".env.example",
        ".env.sample",
        ".env.template",
        "deploy/.env.example",
        "settings.env",
        ".envrc",
        "env",
    ):
        assert find_secrets(path, "") == [], path


# review: the findings, in words the firm's security team reads.


def test_a_clean_repository_has_an_empty_review():
    assert review({}) == []
    assert review({"README.md": "# Intake\n", ".env.example": "MODEL_API_KEY=\n"}) == []


def test_each_finding_says_what_it_is_and_what_to_do():
    files = {"b.py": 'SIGNING_KEY = "acme"\n', "a.yml": f"x: {KEY_ID}\nurl: {URL}\n", ".env": ""}
    assert review(files) == [
        f".env: {ENV_FILE}",
        f"a.yml:1: an AWS access key ID; {FIX}",
        f"a.yml:2: a password inside a URL; {FIX}",
        f"b.py:1: a value for SIGNING_KEY; {FIX}",
    ]


def test_the_pilot_has_six_findings():
    assert review(load_pilot()) == [
        f".env: {ENV_FILE}",
        f".env:1: a value for MODEL_API_KEY; {FIX}",
        f".env:2: a password inside a URL; {FIX}",
        f".github/workflows/deploy.yml:7: an AWS access key ID; {FIX}",
        f"intake/settings.py:4: a value for FALLBACK_API_KEY; {FIX}",
        f"intake/settings.py:6: a password inside a URL; {FIX}",
    ]


def test_the_review_never_repeats_a_secret():
    secrets = ("acme-pilot-not-a-real-key", "acme-fallback-not-a-real-key", "acme-demo-not-a-real-password", KEY_ID)
    for line in review(load_pilot()):
        assert not any(secret in line for secret in secrets), line
