"""Tests for step 4.5. The log is in memory: no database, no network."""

import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone

import pytest

from main import GENESIS, Enquiry, Entry, body, entry_hash, record, verify

ENQUIRY = Enquiry(
    number="E-1001",
    client_name="Invented Client Hartley",
    matter="residential lease dispute",
    text="My landlord in Leicester has kept my deposit of 1,450 pounds since March.",
)
NINE = datetime(2027, 1, 18, 9, 0, tzinfo=UTC)


def morning():
    log = []
    record(log, "intake-officer-1", "create", ENQUIRY, NINE)
    record(log, "fee-earner-7", "view", ENQUIRY, NINE + timedelta(minutes=20))
    record(log, "fee-earner-7", "change", ENQUIRY, NINE + timedelta(minutes=25), ("matter", "text"))
    record(log, "supervisor-2", "decide", ENQUIRY, NINE + timedelta(hours=1))
    return log


# entry_hash: one way to write an entry, so one hash.


def test_the_hash_is_sha256_of_canonical_json_with_prev():
    fields = {"who": "fee-earner-7", "position": 1, "fields": ["matter"]}
    text = '{"fields":["matter"],"position":1,"prev":"' + GENESIS + '","who":"fee-earner-7"}'
    assert entry_hash(fields, GENESIS) == hashlib.sha256(text.encode()).hexdigest()


def test_key_order_does_not_matter_and_every_value_does():
    a = {"position": 1, "who": "fee-earner-7"}
    assert entry_hash(a, GENESIS) == entry_hash({"who": "fee-earner-7", "position": 1}, GENESIS)
    assert entry_hash(a, GENESIS) != entry_hash({**a, "who": "fee-earner-8"}, GENESIS)
    assert entry_hash(a, GENESIS) != entry_hash(a, "1" * 64)


def test_text_beyond_ascii_is_hashed_as_utf_8():
    fields = {"who": "Zoë"}
    text = json.dumps({"prev": GENESIS, "who": "Zoë"}, separators=(",", ":"), ensure_ascii=False)
    assert entry_hash(fields, GENESIS) == hashlib.sha256(text.encode("utf-8")).hexdigest()


# record: who, what and when, chained, and nothing the client wrote.


def test_each_entry_is_chained_to_the_one_before():
    log = morning()
    assert [entry.position for entry in log] == [1, 2, 3, 4]
    assert log[0].prev == GENESIS
    assert all(later.prev == earlier.hash for earlier, later in zip(log, log[1:], strict=False))
    assert all(entry.hash == entry_hash(body(entry), entry.prev) for entry in log)


def test_an_entry_records_who_what_and_when_by_the_enquirys_number():
    entry = morning()[2]
    assert (entry.who, entry.action, entry.enquiry, entry.fields) == (
        "fee-earner-7",
        "change",
        "E-1001",
        ("matter", "text"),
    )
    assert entry.at == NINE + timedelta(minutes=25)


def test_nothing_the_client_wrote_is_in_the_log():
    written = json.dumps([entry.model_dump(mode="json") for entry in morning()])
    for value in (ENQUIRY.client_name, ENQUIRY.matter, ENQUIRY.text, "Hartley", "Leicester", "1,450"):
        assert value not in written, value


def test_a_time_is_kept_in_utc_and_a_time_without_a_zone_is_refused():
    log = []
    london_summer = timezone(timedelta(hours=1))
    entry = record(log, "fee-earner-7", "view", ENQUIRY, datetime(2027, 7, 1, 10, 0, tzinfo=london_summer))
    assert entry.at == datetime(2027, 7, 1, 9, 0, tzinfo=UTC) and entry.at.utcoffset() == timedelta(0)
    assert body(entry)["at"] == "2027-07-01T09:00:00+00:00"
    with pytest.raises(ValueError, match="no time zone"):
        record(log, "fee-earner-7", "view", ENQUIRY, datetime(2027, 7, 1, 10, 0))
    assert len(log) == 1


def test_only_an_enquirys_own_fields_may_be_named_as_changed():
    log = []
    for name in ("deposit", "number"):
        with pytest.raises(ValueError, match=f"{name} is not a field of an enquiry."):
            record(log, "fee-earner-7", "change", ENQUIRY, NINE, (name,))
    assert log == []


# verify: an edit, a removal, a move and a cut end are all found.


def test_a_log_as_written_has_no_problems():
    log = morning()
    assert verify(log) == [] and verify(log, log[-1].hash) == []
    assert verify([], GENESIS) == [] and verify([]) == []


def test_an_entry_edited_in_place_is_found():
    log = morning()
    log[1] = log[1].model_copy(update={"who": "someone-else"})
    assert verify(log) == ["Entry 2 was changed after it was written."]


def test_an_edit_with_its_hash_worked_out_again_breaks_the_next_link():
    log = morning()
    changed = log[1].model_copy(update={"who": "someone-else"})
    log[1] = changed.model_copy(update={"hash": entry_hash(body(changed), changed.prev)})
    assert verify(log) == ["Entry 3 does not follow the one before it: an entry was removed, added or moved."]


def test_a_removed_entry_is_found():
    log = morning()
    del log[1]
    assert verify(log) == [
        "Entry 2 does not follow the one before it: an entry was removed, added or moved.",
        "Entry 2 says it is entry 3.",
        "Entry 3 says it is entry 4.",
    ]


def test_two_entries_swapped_are_found():
    log = morning()
    log[1], log[2] = log[2], log[1]
    found = verify(log)
    assert "Entry 2 does not follow the one before it: an entry was removed, added or moved." in found
    assert "Entry 2 says it is entry 3." in found


def test_a_first_entry_that_does_not_start_from_genesis_is_found():
    log = morning()
    first = log[0].model_copy(update={"prev": "f" * 64})
    log[0] = first.model_copy(update={"hash": entry_hash(body(first), first.prev)})
    assert verify(log)[0] == "Entry 1 does not follow the one before it: an entry was removed, added or moved."


def test_entries_cut_from_the_end_are_found_only_with_an_anchor():
    log = morning()
    anchor = log[-1].hash
    assert verify(log[:-1]) == []
    assert verify(log[:-1], anchor) == [
        "The log does not end at its anchor: entries were removed from the end, or added after it."
    ]
    assert verify([], anchor) == verify(log[:-1], anchor)


def test_an_entry_cannot_be_changed_in_memory():
    with pytest.raises(Exception, match="frozen"):
        morning()[0].who = "someone-else"
    assert isinstance(morning()[0], Entry)
