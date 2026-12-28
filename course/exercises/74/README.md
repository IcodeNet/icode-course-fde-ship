# The audit log

**The goal of this step:** apply step 4.5's chained audit log to [the client intake assistant](https://github.com/IcodeNet/icode-law-intake-assistant): every view, export and change of an enquiry recorded, one entry per enquiry, each holding the hash of the one before, and a day's log checked against the service's own record of what was asked, so that an export left out of the log, or an entry quietly changed, is found.

## Concept

Step 7.4 decides who may read an enquiry. The brief asks for proof of who did: "Every view, export and change of an enquiry is in the audit log." [Step 4.5](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/48/README.md) builds a log nobody can quietly change. The pilot had a log too, and it recorded every time someone opened an enquiry on screen. It did not record changes, and it did not record exports: a fee-earner who downloaded a spreadsheet of three clients' enquiries left no trace at all, although that is the action that matters most if the spreadsheet ends up somewhere it should not.

## Theory

**One entry per enquiry.** `entries_for` turns one request to the service into the entries it must leave. A view or a change touches one enquiry and leaves one entry. An export of three enquiries leaves three: an entry that says "an export" without naming what was in it cannot answer the question a client asks, "who has seen my enquiry?" A request that touches no enquiry, such as a health check or a sign-in, leaves none. Each entry says when (`at`, in UTC), who (`who`, the person's object id from their token, step 7.4, which the firm's directory turns into a name), what (`action`) and which enquiry, by its number, never with the client's words.

**The chain.** `record` adds an entry with its position, the previous entry's hash (`prev`, or `GENESIS`, 64 zeros, for the first) and its own `hash`: SHA-256 over the entry and `prev`, written as canonical JSON, exactly as step 4.5 does. `broken_at`, given, walks the chain: an entry edited, removed from the middle or moved no longer follows from the one before, and its position is named. An entry cut off the end leaves a chain that still holds: [step 4.5](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/48/README.md) finds that with an anchor, the latest hash kept outside the log, and this step relies on it.

**The check against what happened.** A chain proves the log was not changed after it was written. It cannot prove that everything was written. So `log_problems` compares the log with `events.json`, the service's own request log for the day: every entry the requests call for must be in the audit log, with the same time, person, action and enquiry. Against the pilot's log it finds the missed change and all three exported enquiries. In production the two logs are written by different parts of the system, so a gap in one shows in the other. The check compares whole entries, so a timestamp written differently in the two logs (`Z` and `+00:00`) would show as missing: the service writes both the same way.

## Check questions

```question
id: export-entries
prompt: A fee-earner exports three enquiries at once. How many audit entries must the log hold for it?
options:
  - One, for the export
  - Three, one for each enquiry exported
  - None, an export is not a view
answer: Three, one for each enquiry exported
explanation: >-
  The log must answer "who has seen this enquiry?" for each client, so each enquiry in the export is named.
```

```question
id: chain-cannot
prompt: The chain in the pilot's log is unbroken, yet the check finds entries missing. How can both be true?
options:
  - The check is wrong
  - A chain proves nothing written was changed, not that everything was written; the missing entries were never recorded
  - The hashes were computed in another order
answer: A chain proves nothing written was changed, not that everything was written; the missing entries were never recorded
explanation: >-
  That is why the log is compared with the service's own record of its requests.
```

```question
id: why-who
prompt: In your own words, why does each entry name the person by their object id rather than their display name?
answer: >-
  A display name can change or be shared by two people; the object id in the token never changes and belongs to one
  account. The firm's directory turns it into a name when someone reads the log.
explanation: >-
  Step 4.2 maps groups by object id for the same reason.
```

## Hands-on

`main.py` gives you `GENESIS`, `AUDITED`, `FIELDS`, `load`, `entry_hash`, `broken_at` and `demo()`, and `events.json`, `log.json` and `log-pilot.json`. Write three functions, and read `test_main.py` first:

- `entries_for(event)`: the entries one request must leave in the log.
- `record(log, entry)`: one entry added to the end of the log, chained.
- `log_problems(events, log)`: the chain, and every entry the day's requests call for.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/74`): the firm's log holds the whole day, and the pilot's misses a change and an export.

## Recap and next

Every view, export and change of an enquiry is recorded, and the log is checked against what happened. **Next:** step 7.6 checks the infrastructure the service runs on: the UK, a private network, an egress allow-list and retention.
