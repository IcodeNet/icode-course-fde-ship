# An audit log nobody can quietly change

## Concept

Steps 4.1 to 4.4 decide who may see and change each enquiry. Nothing yet records who *did*. A law firm is asked that question: by a client who asks who read their enquiry, by its regulator, by its insurer after a complaint, and by its own partners when a matter goes wrong. The pilot wrote ordinary log lines, which anyone with access to the log store could edit or delete, and which held the enquiry's text, so the log itself leaked client data. This step writes an **audit log**: one entry for every view and change of an enquiry, saying who, what and when, built so that an edited or deleted entry is found, and holding no client's words.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**Who, what and when, and nothing more.** Each `Entry` holds its position, the time in UTC (Coordinated Universal Time, so entries from different servers compare correctly; a time with no zone is refused), who did it (the `sub` from the person's token, step 4.1: its subject, a fixed id for the person), the action (`create`, `view`, `change` or `decide`), the enquiry's **number**, and for a change the **names** of the fields it touched (`matter`, `text`), never their values. The client's name, the matter and what they wrote stay in the enquiry itself, where step 4.2's roles protect them. An audit log is read by more people, and kept for longer, than any enquiry; copying client data into it would undo the care taken everywhere else. UK GDPR asks for just this: personal data limited to what is necessary for the purpose (**data minimisation**, [ICO: data minimisation](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-protection-principles/a-guide-to-the-data-protection-principles/data-minimisation/)). [Step 3.3](https://github.com/IcodeNet/icode-course-fde-ship/blob/main/course/exercises/34/README.md) kept secrets and personal data out of ordinary logs by filtering; here the entry simply has no place for them.

**A chain of hashes.** A **hash** (here SHA-256, from Python's [`hashlib`](https://docs.python.org/3/library/hashlib.html)) turns any data into 64 hexadecimal characters; change one character of the data and the hash changes completely, and nobody can find other data with the same hash. Each entry's hash covers its own fields **and the hash of the entry before it** (`prev`; the first entry's `prev` is `GENESIS`, 64 zeros). So the entries form a chain:

| Change someone makes | What `verify` finds |
|---|---|
| Edits an entry in place | Its hash no longer matches its fields: "Entry 2 was changed after it was written." |
| Edits an entry and works its hash out again | The next entry's `prev` no longer matches: "Entry 3 does not follow the one before it" |
| Removes, adds or moves an entry | The `prev` of the entry after the gap no longer matches, and the positions are out of step |
| Removes the last entries | Nothing in the chain: every link left is intact |

The hash must be worked out the same way every time, by every program that checks it, so `entry_hash` writes **canonical JSON**: keys sorted, no spaces, text as UTF-8. Two programs that write the same entry get the same hash.

**The anchor.** The last row of the table is the chain's limit: whoever can rewrite the log can cut entries off its end, or rewrite the whole chain from the first changed entry onwards, with hashes that all match. So the service publishes the last hash, the **anchor**, somewhere the log's writer cannot change, every so often or after each entry: for example an Azure storage container with a locked time-based retention policy, where data "can't be modified or deleted" for the interval set ([immutable storage for Azure Blob Storage](https://learn.microsoft.com/en-us/azure/storage/blobs/immutable-storage-overview)), or an Amazon S3 bucket with Object Lock. `verify(log, anchor)` then checks that the log still ends where the anchor says. The chain makes any change visible; the anchor makes sure the visible part is all of it.

**What the log does not do.** It does not stop anyone changing it; it makes a change *found*. It records only what the service sees: a person who copies an enquiry from their screen leaves one `view` entry. And it is only as good as the routes that call `record`: every route of step 4.2 that shows or changes an enquiry calls it, after the role check and before the answer leaves.

## Check questions

```question
id: why-chain
prompt: Someone with access to the log store deletes entry 2 of 4. How does verify find it?
options:
  - It cannot; the remaining entries are all valid
  - The entry that was third now holds, as prev, the hash of the deleted entry, which is not the hash of the entry now before it
  - The log's file size changes
answer: The entry that was third now holds, as prev, the hash of the deleted entry, which is not the hash of the entry now before it
explanation: >-
  Each entry is tied to the one before it. Removing, adding or moving an entry breaks the link at that point.
```

```question
id: why-anchor
prompt: Why does the service also keep the last hash somewhere the log's writer cannot change?
options:
  - To make the log faster to read
  - Because entries cut from the end leave a chain that is intact, and only a copy of the last hash kept elsewhere shows that something is missing
  - Because SHA-256 can be reversed
answer: Because entries cut from the end leave a chain that is intact, and only a copy of the last hash kept elsewhere shows that something is missing
explanation: >-
  The chain finds a change inside it. The anchor finds a change at its end, or a chain rewritten from the start.
```

```question
id: no-text
prompt: A fee-earner changes an enquiry's matter from "lease" to "deposit dispute". What does the audit entry hold?
options:
  - The old and the new matter, so the change can be undone
  - Who, when, the action change, the enquiry's number, and the field name matter, but neither value
  - The whole enquiry, before and after
answer: Who, when, the action change, the enquiry's number, and the field name matter, but neither value
explanation: >-
  The values are client data. The enquiry's own history keeps them, protected by its roles; the audit log says who
  touched what, and is read more widely.
```

```question
id: canonical
prompt: In your own words, why must entry_hash write the JSON with sorted keys and no spaces?
answer: >-
  Because the checker works the hash out again from the entry's fields. If the same entry could be written in two
  ways, two honest programs would get two different hashes, and an untouched entry would look changed.
explanation: >-
  A hash compares bytes, not meaning, so the bytes must be fixed.
```

## Hands-on

`main.py` gives you `GENESIS`, `Action`, `Enquiry`, `Entry` (frozen: an entry cannot be changed in memory), `body` (what an entry's hash covers) and `demo()`. Write three functions, and read `test_main.py` first:

- `entry_hash(fields, prev)`: the SHA-256 of the entry's canonical JSON with `prev`.
- `record(log, who, action, enquiry, at, changed)`: add an entry to the end of the log.
- `verify(log, anchor)`: what is wrong with a log.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/48`): a morning's log checked as written, then with one entry edited, one removed, and the last cut off.

## Recap and next

Every view and change is recorded, a change to the record is found, and the record holds no client's words. **Next:** step 4.6, the module's recap.
