# Nothing secret in a log

## Concept

Steps 3.1 and 3.2 keep the service's secrets in a store and change them on schedule. They can still leak through the one place every engineer, every support contractor and every log tool reads: the logs. The pilot's logs held the database URL with its password, in the message of a connection error, and the name, email address and phone number of every client whose enquiry failed. Log storage is kept for months, copied to other systems, and read by people who should never see either. This step puts a filter in front of every log handler that takes secrets and personal data out of each line and each error before anything is written.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**Where the leaks come from.** A secret rarely reaches a log because someone wrote `log.info(api_key)`. It reaches it inside something else: an exception's message (a database driver that prints the URL it failed to reach), a request URL with a token in its query string, a whole settings object logged at start-up, a traceback whose source line holds the value. Personal data arrives the same way: a client's message logged "for debugging", an error that quotes the enquiry. [Course 1's step 5.5](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/58/README.md) wrote structured logs, and [course 5's step 1.3](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/course/exercises/14/README.md) took personal data out of eval cases; here the same care sits at the log boundary, for every line the service writes.

**Redact the whole record, at the handler.** Python's logging builds a line from a **record**: the message, its arguments, the exception (`exc_info`) and the stack (`stack_info`). A **filter** on a handler sees every record before the handler writes it. `scrub` makes the record safe in place:

- the message with its arguments put in (`record.getMessage()`), redacted, and the arguments cleared, so no formatter puts the originals in again;
- the exception's whole traceback, redacted, kept as `exc_text`, with `exc_info` cleared: Python's `Formatter` adds `exc_text` to the line when it is set, and only writes the traceback from `exc_info` when `exc_text` is empty, so clearing `exc_info` stops the original from being written again;
- the stack, redacted.

The traceback matters most: it holds the exception's message, every chained exception's message, and the source line that raised it.

**What is replaced, in this order.**

1. **The service's secrets**, as they are and URL-quoted (`urllib.parse.quote`, as a value appears inside a query string), the longest first, so a secret that contains another is replaced whole. The filter is given the values read from the store (step 3.1), so it replaces those exact values: no pattern can guess every key format, and the store knows every one.
2. **Email addresses.**
3. **UK phone numbers**, in the many ways people write them: `0115 496 0123`, `01154960123`, `+44 (0)115 496 0123`, `(0115) 496-0123`, `07700 900123`. The check finds text that starts with `+44` or `0` and goes on with digits, spaces, hyphens, dots and brackets, then reads only its digits (with `+44` written as `0`) and accepts 10 or 11 digits that start with a single 0. Reading the digits, a **normal form**, is what catches a number written with spaces; a pattern for one way of writing would miss the others. When the whole match is too long, because other figures sit beside the number (`07700 900123 2 adults`, a time, a date, or two numbers in a row), `phones` looks inside it: from each space-separated part that can start a UK number (`+44`, or `0` and two to four more digits), it takes the longest run of whole parts that is one, so the number goes and the other figures stay. The numbers in this step come from Ofcom (Ofcom is the UK's communications regulator), whose list "Telephone numbers for use in TV and radio drama programmes" keeps ranges such as 0115 496 0000 to 0115 496 0999, 07700 900000 to 07700 900999 and 01632 960000 to 01632 960999, which it gives to no provider. One test also uses `01632 96012`: ten digits in the 01632 code, outside that drama range, to show a ten-digit number.
4. **Client names**, from the enquiry being handled, in any case and with any spacing between their words, as whole words, so `Priya Shah` goes and `Priya Shahid` stays.

Each becomes a marker (`[secret]`, `[email]`, `[phone]`, `[name]`), so a reader still sees that something was there.

**What a filter cannot do.** It replaces what it is told about and what its patterns find. A secret it was not given, a name in a misspelling, an address in a format no pattern knows, or a number written `0044 115 …` (the international form this check does not read) still gets through. So does anything passed with `extra=` to a log call: those fields become attributes of the record that a structured formatter may write, and `scrub` does not look at them. And a log call whose arguments do not fit its message keeps the message alone, with a note, so that a mistake in logging never fails the request. So the filter is the last line, not the only one: log identifiers (an enquiry's id, a secret's version id from step 3.1) rather than contents, and keep personal data out of messages in the first place.

## Check questions

```question
id: exception-message
prompt: The service logs "The database refused the connection" with log.exception, and the driver's error holds the database URL with its password. Where does the password appear if only the message is redacted?
options:
  - Nowhere; the message has no password
  - In the traceback the formatter adds, which holds the exception's message and the line that raised it
  - Only in the database's own logs
answer: In the traceback the formatter adds, which holds the exception's message and the line that raised it
explanation: >-
  That is why scrub redacts the whole traceback and clears exc_info, so the original is never written.
```

```question
id: normal-form
prompt: The filter knows the pattern 0115 496 0123. Why does it still miss "(0115) 496-0123" unless it reads digits only?
options:
  - Because brackets are not allowed in phone numbers
  - Because the same number can be written with spaces, hyphens, dots, brackets or +44, and only its digits are the same in every form
  - Because the number is not in the UK
answer: Because the same number can be written with spaces, hyphens, dots, brackets or +44, and only its digits are the same in every form
explanation: >-
  Compare in a normal form: take out what varies, then decide.
```

```question
id: why-values
prompt: Why does the filter replace the exact values read from the secret store, rather than look for text that looks like a key?
options:
  - Because patterns are slow
  - Because no pattern can know every key and password format, and the store knows every secret the service holds
  - Because secrets are always long
answer: Because no pattern can know every key and password format, and the store knows every secret the service holds
explanation: >-
  A pattern finds keys of a known shape; the values themselves find every one the service has, whatever its shape.
```

```question
id: filter-limits
prompt: In your own words, why is the filter the last line of defence and not the only one?
answer: >-
  It only replaces the secrets it is given and the personal data its patterns find. A misspelt name or an address in
  an unusual form gets through, so the service should log identifiers rather than contents in the first place.
explanation: >-
  Log less, and redact what is logged.
```

## Hands-on

`main.py` gives you the markers `SECRET`, `EMAIL`, `PHONE` and `NAME`, the patterns `EMAIL_ADDRESS`, `PHONE_LIKE` and `PHONE_START`, `RedactingFilter` (a filter that calls `scrub`) and `logger_to`, a logger that writes through it. Write four functions, and read `test_main.py` first:

- `uk_phone(text)` says whether text is a UK phone number, read in its normal form.
- `phones(found)` replaces each UK number inside one `PHONE_LIKE` match, even with other figures beside it.
- `redact(text, secrets, names)` replaces secrets, email addresses, phone numbers and names.
- `scrub(record, secrets, names)` makes one log record safe, its exception and stack included.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/34`): an enquiry line and a database error, logged with an invented client and password, come out with markers in their place, the traceback's source line included.

## Recap and next

Every line the service writes, and every error, now passes a filter that takes out its secrets, by value, and its clients' personal data, in a normal form. **Next:** step 3.4. The service no longer leaks secrets at run time; the last way in is a secret committed to the repository.
