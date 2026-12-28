"""Step 6.5: a restore drill and the handover. A restore from a backup into a new database, timed against the
firm's targets and checked row by row; then the handover: every account, key and alert owned by the firm, and every
runbook entry run by someone there.

Everything here reads files beside this one: the drill's log, the handover list and step 6.4's runbook. No database,
no cloud and no network. Run it with `python main.py`.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent

# The firm's targets for a restore. Recovery time objective (RTO): the longest the service may be down. Recovery
# point objective (RPO): the most data, counted in time, that a restore may lose.
RTO = timedelta(hours=2)
RPO = timedelta(minutes=15)
# Every address at the firm ends with this.
FIRM = "@acme-law.example"


def load(name: str) -> dict[str, Any]:
    """A JSON file beside this one."""
    data: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return data


def in_words(span: timedelta) -> str:
    """A span of time in hours, minutes and seconds, for a person, each part only when it is not zero: "2 hours",
    "1 hour 21 minutes", "2 hours 30 seconds" (so a drill 30 seconds over its target never reads as on it); "0
    minutes" for no time at all."""
    hours, rest = divmod(int(span.total_seconds()), 3600)
    minutes, seconds = divmod(rest, 60)
    parts = [
        f"{number} {unit}{'s' if number != 1 else ''}"
        for number, unit in ((hours, "hour"), (minutes, "minute"), (seconds, "second"))
        if number
    ]
    return " ".join(parts) or "0 minutes"


def moment(drill: dict[str, Any], field: str) -> datetime:
    """One of the drill's times. A time with no time zone raises ValueError("<field> has no time zone"): the drill is
    timed in UTC, and a time read in this computer's zone could be an hour out."""
    when = datetime.fromisoformat(drill[field])
    if when.tzinfo is None or when.utcoffset() is None:
        raise ValueError(f"{field} has no time zone")
    return when


def drill_problems(drill: dict[str, Any], rto: timedelta = RTO, rpo: timedelta = RPO) -> list[str]:
    """Why the drill does not show that the firm can restore. Empty means it does. In this order:
    - restored into the live database ("restored" equal to "live"): "The drill restored into the live database
      (<live>); restore into a new instance."
    - the service down for longer than `rto`, from "failure_at" until "checked_at" (when the restored database was
      checked and the service moved across, not when the database first came up): "The service was back after
      <span>, over the firm's recovery time objective of <rto>."
    - more data lost than `rpo`, from "restore_point" to "failure_at": "The restore lost <span> of data, over the
      firm's recovery point objective of <rpo>."
    - then for each table in rows["backup"], in its order: one missing from rows["restored"]: "<table> is missing
      from the restored database."; one with another count: "<table> has <n> rows, not the backup's <m>."
    Spans are in_words. Times come from `moment`, so one with no time zone raises ValueError."""
    problems = []
    if drill["restored"] == drill["live"]:
        problems.append(f"The drill restored into the live database ({drill['live']}); restore into a new instance.")
    down = moment(drill, "checked_at") - moment(drill, "failure_at")
    if down > rto:
        problems.append(
            f"The service was back after {in_words(down)}, over the firm's recovery time objective of {in_words(rto)}."
        )
    lost = moment(drill, "failure_at") - moment(drill, "restore_point")
    if lost > rpo:
        problems.append(
            f"The restore lost {in_words(lost)} of data, over the firm's recovery point objective of {in_words(rpo)}."
        )
    restored = drill["rows"]["restored"]
    for table, count in drill["rows"]["backup"].items():
        if table not in restored:
            problems.append(f"{table} is missing from the restored database.")
        elif restored[table] != count:
            problems.append(f"{table} has {restored[table]} rows, not the backup's {count}.")
    return problems


def is_firms(email: str) -> bool:
    """True when an address belongs to someone at the firm: it ends with FIRM, in any case, with a name before it.
    "sam@northgate-ai.example" and "x@notacme-law.example" do not."""
    return email.lower().endswith(FIRM) and len(email) > len(FIRM)


def handover_problems(handover: dict[str, Any], runbook: dict[str, Any]) -> list[str]:
    """Why the firm cannot take the service over yet. Empty means it can.
    - each of handover["things"] (an account, a key or an alert), in order, whose "owner" is not the firm's
      (is_firms): "<name> is owned by <owner>, not by someone at the firm."
    - then each runbook entry's task, in the runbook's order, that no one at the firm has run (no item in
      handover["tried"] for that task whose "by" is the firm's): "Nobody at the firm has run the runbook's
      '<task>'.", with the task's name in single quotes."""
    problems = [
        f"{thing['name']} is owned by {thing['owner']}, not by someone at the firm."
        for thing in handover["things"]
        if not is_firms(thing["owner"])
    ]
    done = {item["task"] for item in handover["tried"] if is_firms(item["by"])}
    problems += [
        f"Nobody at the firm has run the runbook's '{entry['task']}'."
        for entry in runbook["entries"]
        if entry["task"] not in done
    ]
    return problems


def demo() -> None:
    """The firm's drill and handover, then the pilot's."""
    runbook = load("runbook.json")
    for drill, handover in (("drill.json", "handover.json"), ("drill-pilot.json", "handover-pilot.json")):
        print(f"{drill} and {handover}:")
        found = drill_problems(load(drill)) + handover_problems(load(handover), runbook)
        for line in found or ["The restore meets the firm's targets, and the firm owns and has run everything."]:
            print(" ", line)


if __name__ == "__main__":
    demo()
