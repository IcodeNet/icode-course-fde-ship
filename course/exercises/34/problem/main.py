"""Step 3.3: nothing secret in a log. A logging filter that takes the service's secrets and a client's personal data
(names, email addresses, UK phone numbers) out of every log line and every error, before any handler writes it.

Everything here is Python's own logging, with invented secrets and an invented client: no network. Run it with
`python main.py`.
"""

import io
import logging
import re
import traceback
from urllib.parse import quote

# What each kind of finding becomes in the log.
SECRET, EMAIL, PHONE, NAME = "[secret]", "[email]", "[phone]", "[name]"
# An email address: something@domain.tld.
EMAIL_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# Text that may be a UK phone number: it starts with +44 or 0 (or a bracket before the 0), and goes on with digits,
# spaces, hyphens, dots and brackets, ending in a digit. uk_phone decides whether it is one.
PHONE_LIKE = re.compile(r"(?<![\w+])(?:\+44|\(?0)[\d\s().-]{8,}\d(?!\w)")
# A space-separated part that can start a UK number: +44, or 0 (or a bracket and 0) and two to four more digits.
PHONE_START = re.compile(r"\+44|\(?0\d{2,4}")


def uk_phone(text: str) -> bool:
    """True when `text` is a UK phone number as this check reads one: once everything but the digits is taken out, and
    a leading 44 (from +44) is written as 0, it is 10 or 11 digits long and starts with 0, and the 0 is not followed
    by another 0. "0115 496 0123", "+44 (0)115 496 0123", "07700 900123" and "(0115) 496-0123" are; "0115 496" and
    "00 44 115" are not.
    """
    raise NotImplementedError("Not implemented: uk_phone")


def phones(found: str) -> str:
    """A PHONE_LIKE match with each UK phone number in it replaced by PHONE.

    When uk_phone accepts the whole match, it all becomes PHONE. Otherwise the match may hold a number with other
    figures beside it ("07700 900123 2 adults", or two numbers in a row): split it into its space-separated parts,
    keeping the spaces between them, and from each part that PHONE_START matches at its start, find the longest run of
    whole parts from there that uk_phone accepts, replace that run, and go on after it. Parts in no accepted run stay
    as they are.
    """
    raise NotImplementedError("Not implemented: phones")


def redact(text: str, secrets: list[str], names: list[str]) -> str:
    """`text` with every secret and every piece of personal data replaced, in this order:

    1. each secret in `secrets`, as it is and URL-quoted (urllib.parse.quote with safe=""), by SECRET; the longest
       secret first, so one that holds another is replaced whole. An empty secret is ignored.
    2. each EMAIL_ADDRESS by EMAIL;
    3. each UK phone number in a PHONE_LIKE match by PHONE, as phones finds them;
    4. each name in `names`, in any case, with any run of spaces or line breaks between its words, as a whole word, by
       NAME.
    """
    raise NotImplementedError("Not implemented: redact")


def scrub(record: logging.LogRecord, secrets: list[str], names: list[str]) -> bool:
    """Make one log record safe to write, in place, and return True so that the record is still logged.

    - Its message, with its arguments put in (record.getMessage()), redacted; the arguments then cleared, so no
      handler puts them in again. When the arguments do not fit the message (getMessage raises TypeError or
      ValueError), the message alone is kept, with " [log arguments that did not fit were dropped]" after it, so a
      mistake in a log call never fails the request.
    - Its exception, when it has one: the whole traceback text (traceback.format_exception), redacted, kept as
      `exc_text`, and `exc_info` cleared, so no formatter writes the traceback again from the exception itself.
    - Its stack, when it has one (`stack_info`), redacted.
    """
    raise NotImplementedError("Not implemented: scrub")


class RedactingFilter(logging.Filter):
    """A filter for a handler: every record it passes is scrubbed first."""

    def __init__(self, secrets: list[str], names: list[str]) -> None:
        super().__init__()
        self.secrets, self.names = secrets, names

    def filter(self, record: logging.LogRecord) -> bool:
        return scrub(record, self.secrets, self.names)


def logger_to(stream: io.StringIO, secrets: list[str], names: list[str]) -> logging.Logger:
    """A logger that writes to `stream`, through a RedactingFilter on its handler."""
    logger = logging.getLogger(f"intake.{id(stream)}")
    logger.handlers.clear()
    logger.propagate = False
    handler = logging.StreamHandler(stream)
    handler.addFilter(RedactingFilter(secrets, names))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger


if __name__ == "__main__":
    stream = io.StringIO()
    secrets = ["sk-test-invented-model-key", "acme-demo-not-a-real-password"]
    log = logger_to(stream, secrets, ["Priya Shah"])
    log.info("Enquiry from %s <%s>, phone %s", "priya shah", "priya.shah@client.example", "0115 496 0123")
    try:
        raise ConnectionError("postgresql://intake:acme-demo-not-a-real-password@db.acme-law.example refused")
    except ConnectionError:
        log.exception("The database refused the connection")
    print(stream.getvalue())
