"""Step 4.5: an audit log nobody can quietly change. Every view and change of an enquiry is recorded with who, what
and when; each entry holds the hash of the one before, so an entry edited, removed or moved is found; and no
enquiry's words are ever written into the log.

Everything here is in memory, with the standard library's hashlib. Run it with `python main.py`.
"""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

# The "previous hash" of the first entry: 64 zeros, the length of a SHA-256 hash written in hexadecimal.
GENESIS = "0" * 64

Action = Literal["create", "view", "change", "decide"]


class Enquiry(BaseModel):
    """An invented enquiry: its number, and what the client wrote, which the log never holds."""

    number: str
    client_name: str
    matter: str
    text: str


class Entry(BaseModel):
    """One line of the audit log. Frozen: an entry is written once.

    `position` counts from 1; `at` is in UTC; `who` is the signed-in person's `sub` (step 4.1); `fields` names the
    enquiry's fields a change touched, never their values; `prev` is the hash of the entry before (GENESIS for the
    first); `hash` is entry_hash of this entry's body and `prev`.
    """

    model_config = ConfigDict(frozen=True)

    position: int
    at: datetime
    who: str
    action: Action
    enquiry: str
    fields: tuple[str, ...]
    prev: str
    hash: str


def body(entry: Entry) -> dict[str, Any]:
    """What an entry's hash covers: every field but `prev` and `hash`, as JSON values (`at` in ISO 8601)."""
    return {
        "position": entry.position,
        "at": entry.at.isoformat(),
        "who": entry.who,
        "action": entry.action,
        "enquiry": entry.enquiry,
        "fields": list(entry.fields),
    }


def entry_hash(fields: dict[str, Any], prev: str) -> str:
    """SHA-256, in lower-case hexadecimal, of the canonical JSON of `fields` with "prev": prev added.

    Canonical means one way to write the same data: keys sorted, no spaces (separators "," and ":"), and text kept
    as it is (ensure_ascii=False), encoded as UTF-8. Two programs that write the same entry get the same hash.
    """
    text = json.dumps({**fields, "prev": prev}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def record(
    log: list[Entry], who: str, action: Action, enquiry: Enquiry, at: datetime, changed: tuple[str, ...] = ()
) -> Entry:
    """Add one entry to the end of `log` and give it.

    - `at` without a time zone: raise ValueError("The time has no time zone."); otherwise it is kept in UTC.
    - `changed` names fields of Enquiry other than number; any other name: raise ValueError("<name> is not a field
      of an enquiry."). Only the names are kept, in the order given, never what the fields hold.
    - the enquiry is recorded by its number only: no client name, matter or text.
    - position is len(log) + 1; prev is the last entry's hash, or GENESIS for the first; hash is entry_hash.
    """
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("The time has no time zone.")
    for name in changed:
        if name not in Enquiry.model_fields or name == "number":
            raise ValueError(f"{name} is not a field of an enquiry.")
    prev = log[-1].hash if log else GENESIS
    fields = {
        "position": len(log) + 1,
        "at": at.astimezone(UTC).isoformat(),
        "who": who,
        "action": action,
        "enquiry": enquiry.number,
        "fields": list(changed),
    }
    entry = Entry(**{**fields, "at": at.astimezone(UTC)}, prev=prev, hash=entry_hash(fields, prev))
    log.append(entry)
    return entry


def verify(log: list[Entry], anchor: str | None = None) -> list[str]:
    """What is wrong with a log, entry by entry, counted from 1. Empty means nothing was found.

    For each entry, each that applies:
    - its prev is not the hash stored in the entry before it (GENESIS for the first): "Entry <n> does not follow the
      one before it: an entry was removed, added or moved."
    - its position is not <n>: "Entry <n> says it is entry <position>."
    - entry_hash(body(entry), entry.prev) is not its hash: "Entry <n> was changed after it was written."
    Then, when `anchor` is given (the last hash, kept somewhere the log's writer cannot change), and the last entry's
    hash (GENESIS for an empty log) is not it: "The log does not end at its anchor: entries were removed from the
    end, or added after it."
    """
    problems: list[str] = []
    expected = GENESIS
    for number, entry in enumerate(log, start=1):
        if entry.prev != expected:
            problems.append(f"Entry {number} does not follow the one before it: an entry was removed, added or moved.")
        if entry.position != number:
            problems.append(f"Entry {number} says it is entry {entry.position}.")
        if entry_hash(body(entry), entry.prev) != entry.hash:
            problems.append(f"Entry {number} was changed after it was written.")
        expected = entry.hash
    if anchor is not None and expected != anchor:
        problems.append(
            "The log does not end at its anchor: entries were removed from the end, or added after it."
        )
    return problems


def demo() -> None:
    """A morning's log, checked; then one entry edited, and one removed."""
    enquiry = Enquiry(number="E-1001", client_name="Invented Client", matter="lease", text="My landlord has ...")
    start = datetime(2027, 1, 18, 9, 0, tzinfo=UTC)
    log: list[Entry] = []
    record(log, "intake-officer-1", "create", enquiry, start)
    record(log, "fee-earner-7", "view", enquiry, start + timedelta(minutes=20))
    record(log, "fee-earner-7", "change", enquiry, start + timedelta(minutes=25), ("matter",))
    record(log, "supervisor-2", "decide", enquiry, start + timedelta(hours=1))
    anchor = log[-1].hash
    print("As written:", verify(log, anchor) or "no problems")
    edited = [*log[:1], log[1].model_copy(update={"who": "someone-else"}), *log[2:]]
    print("One entry edited:", verify(edited, anchor))
    print("One entry removed:", verify([*log[:1], *log[2:]], anchor))
    print("The last entry removed:", verify(log[:-1], anchor))


if __name__ == "__main__":
    demo()
