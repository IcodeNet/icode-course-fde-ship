"""Tests for step 3.3. Python's own logging, with invented secrets, an invented client and phone numbers from Ofcom's
ranges kept for drama: no network."""

import io
import logging
from urllib.parse import quote

import pytest

from main import EMAIL, NAME, PHONE, SECRET, logger_to, redact, scrub, uk_phone

KEY = "sk-test-invented-model-key"
PASSWORD = "acme-demo-not-a-real-password"
SECRETS = [KEY, PASSWORD]
NAMES = ["Priya Shah", "Tom O'Neill"]


def record(msg, *args, exc_info=None, stack_info=None):
    return logging.LogRecord("intake", logging.INFO, __file__, 1, msg, args or None, exc_info, sinfo=stack_info)


# uk_phone: a UK number in any of the ways people write one.


def test_uk_numbers_written_in_many_ways_are_phone_numbers():
    for number in (
        "0115 496 0123",
        "01154960123",
        "+44 115 496 0123",
        "+44 (0)115 496 0123",
        "+441154960123",
        "(0115) 496-0123",
        "0115.496.0123",
        "07700 900123",
        "+44 7700 900123",
        "020 7946 0958",
        "0808 157 0123",
        "01632 96012",
    ):
        assert uk_phone(number), number


def test_too_short_too_long_or_not_uk_is_not_a_phone_number():
    for text in ("0115 496", "0115 496 0123 45", "00 44 115 496 0123", "0016 3296 012", "1154960123", "+33 1 23", ""):
        assert not uk_phone(text), text


# redact: secrets, then emails, phones and names.


def test_a_secret_is_replaced_wherever_it_is():
    assert redact(f"key={KEY}; again {KEY}", SECRETS, []) == f"key={SECRET}; again {SECRET}"
    url = "postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example/intake"
    assert redact(url, SECRETS, []) == "postgresql://intake:" + SECRET + "@db.acme-law.example/intake"


def test_a_url_quoted_secret_is_replaced_too():
    secret = "acme/demo+not real=password"
    logged = f"GET /reset?token={quote(secret, safe='')} and raw {secret}"
    assert redact(logged, [secret], []) == f"GET /reset?token={SECRET} and raw {SECRET}"


def test_the_longest_secret_goes_first_and_an_empty_one_is_ignored():
    assert redact("abc-secret-long", ["abc", "abc-secret-long", ""], []) == SECRET
    assert redact("nothing here", [""], []) == "nothing here"


def test_email_addresses_are_replaced():
    text = "from priya.shah+intake@client.example, cc tom@mail.acme-law.example."
    assert redact(text, [], []) == f"from {EMAIL}, cc {EMAIL}."


def test_uk_phone_numbers_are_replaced_however_they_are_written():
    text = "call 0115 496 0123 or +44 (0)7700 900123, or (0115) 496-0124; ref 2027 01 18"
    assert redact(text, [], []) == f"call {PHONE} or {PHONE}, or {PHONE}; ref 2027 01 18"


def test_a_phone_number_beside_other_figures_is_still_replaced():
    assert redact("Phone 07700 900123 2 adults", [], []) == f"Phone {PHONE} 2 adults"
    assert redact("07700 900123 10:30", [], []) == f"{PHONE} 10:30"
    assert redact("0115 496 0123 0115 496 0124", [], []) == f"{PHONE} {PHONE}"
    assert redact("seen 18 01 2027 07700 900123", [], []) == f"seen 18 01 2027 {PHONE}"


def test_numbers_that_are_not_phone_numbers_stay():
    for text in ("order 0115 496", "invoice 00123456789012", "id 01154960123456", "version 0.115.496"):
        assert redact(text, [], []) == text, text


def test_a_name_is_replaced_in_any_case_and_spacing_as_a_whole_word():
    text = "Priya Shah called; PRIYA  SHAH again; priya\nshah wrote; Tom O'Neill too"
    assert redact(text, [], NAMES) == f"{NAME} called; {NAME} again; {NAME} wrote; {NAME} too"
    assert redact("Priya Shahid called", [], NAMES) == "Priya Shahid called"
    assert redact("nothing", [], ["   "]) == "nothing"


def test_a_secret_that_looks_like_an_email_is_a_secret():
    assert redact("token user@pass.example", ["user@pass.example"], []) == f"token {SECRET}"


# scrub: the message, its arguments, the exception and the stack.


def test_the_message_is_redacted_with_its_arguments_in():
    found = record("Enquiry from %s, phone %s, key %s", "Priya Shah", "07700 900123", KEY)
    assert scrub(found, SECRETS, NAMES) is True
    assert found.getMessage() == f"Enquiry from {NAME}, phone {PHONE}, key {SECRET}" and found.args is None


def test_arguments_that_do_not_fit_the_message_never_fail_the_request():
    for found, kept in (
        (record("Enquiry %d from %s", "not a number", "Priya Shah"), "Enquiry %d from %s"),
        (record("only %s", "one", "two"), "only %s"),
    ):
        try:
            passed = scrub(found, SECRETS, NAMES)
        except (TypeError, ValueError) as error:
            pytest.fail(f"scrub raised {type(error).__name__}")
        assert passed is True
        assert found.getMessage() == f"{kept} [log arguments that did not fit were dropped]"


def test_a_secret_inside_an_exceptions_message_is_redacted():
    try:
        raise ConnectionError("postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example refused")
    except ConnectionError as error:
        found = record("The database refused the connection", exc_info=(type(error), error, error.__traceback__))
    scrub(found, SECRETS, NAMES)
    assert found.exc_info is None and PASSWORD not in found.exc_text and SECRET in found.exc_text
    assert "ConnectionError" in found.exc_text and not found.exc_text.endswith("\n")


def test_a_chained_exception_is_redacted_too():
    try:
        try:
            raise ValueError(f"bad key {KEY}")
        except ValueError as inner:
            raise RuntimeError("the model call failed") from inner
    except RuntimeError as error:
        found = record("failed", exc_info=(type(error), error, error.__traceback__))
    scrub(found, SECRETS, NAMES)
    assert KEY not in found.exc_text and "bad key [secret]" in found.exc_text


def test_the_stack_is_redacted():
    found = record("x", stack_info=f"Stack (most recent call last):\n  send(key={KEY!r})")
    scrub(found, SECRETS, NAMES)
    assert KEY not in found.stack_info and SECRET in found.stack_info


def test_a_record_with_no_exception_or_stack_keeps_none():
    found = record("plain")
    scrub(found, SECRETS, NAMES)
    assert found.exc_info is None and found.exc_text is None and found.stack_info is None


# The whole logger: nothing secret reaches the stream.


def test_nothing_secret_reaches_the_log():
    stream = io.StringIO()
    log = logger_to(stream, SECRETS, NAMES)
    log.info("Enquiry from %s <%s>, phone %s", "priya shah", "priya.shah@client.example", "0115 496 0123")
    try:
        raise ConnectionError("postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example refused")
    except ConnectionError:
        log.exception("The database refused the connection for %s", "Priya Shah")
    written = stream.getvalue()
    for leaked in (PASSWORD, "priya", "0115 496 0123", "client.example"):
        assert leaked.lower() not in written.lower(), leaked
    assert written.count(NAME) == 2 and "ConnectionError" in written
