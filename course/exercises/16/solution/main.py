"""Step 1.4: what is inside the image. A scanner's report of known flaws and the image's list of packages, read and
turned into a gate the build must pass.

Everything here reads recorded JSON files beside this one: no Docker, no scanner, no network. Run it with
`python main.py`.
"""

import json
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel

HERE = Path(__file__).parent

# The severities that block a build when a fix is available. Trivy, the scanner, rates each flaw UNKNOWN, LOW,
# MEDIUM, HIGH or CRITICAL.
BLOCKING = frozenset({"CRITICAL", "HIGH"})

# The licences the firm's IT team has agreed to ship, by their SPDX identifiers (the standard short names, such as
# MIT; see https://spdx.org/licenses/).
ALLOWED_LICENCES = frozenset({"MIT", "BSD-3-Clause", "BSD-2-Clause", "Apache-2.0", "PSF-2.0", "ISC"})


class Flaw(BaseModel):
    """One known flaw in one package of the image. `fixed_in` is "" when no fixed version exists yet."""

    id: str
    package: str
    installed: str
    fixed_in: str
    severity: str
    target: str


class Waiver(BaseModel):
    """An agreed exception: one flaw in one package may ship until `expires`, because `owner` said so, for `reason`."""

    id: str
    package: str
    owner: str
    reason: str
    expires: date | None


def load(name: str) -> dict[str, Any]:
    """A recorded JSON file beside this one."""
    recorded: dict[str, Any] = json.loads((HERE / name).read_text(encoding="utf-8"))
    return recorded


def flaws(report: dict[str, Any]) -> list[Flaw]:
    """Every flaw in a Trivy JSON report, in the report's order.

    The report has `Results`, one per target (the operating system's packages, the Python packages, and so on); each
    result has a `Target` and may have `Vulnerabilities`, a list or null. Each vulnerability gives `VulnerabilityID`,
    `PkgName`, `InstalledVersion`, `Severity` and, only when a fixed version exists, `FixedVersion`. A report with no
    `Results`, or results with no vulnerabilities, has no flaws.
    """
    found: list[Flaw] = []
    for result in report.get("Results") or []:
        for item in result.get("Vulnerabilities") or []:
            found.append(
                Flaw(
                    id=item["VulnerabilityID"],
                    package=item["PkgName"],
                    installed=item["InstalledVersion"],
                    fixed_in=item.get("FixedVersion") or "",
                    severity=item["Severity"],
                    target=result["Target"],
                )
            )
    return found


def waiver_problems(waivers: list[Waiver], today: date) -> list[str]:
    """What is wrong with the waivers themselves, one line each, in their order. Empty means none.

    - No owner (empty or only spaces): "<id> in <package>: a waiver needs an owner."
    - No end date: "<id> in <package>: a waiver needs an end date."
    - An end date before today: "<id> in <package>: the waiver ended on <YYYY-MM-DD>."
    A waiver can have more than one problem; its lines come in this order. A waiver that ends today still holds today.
    """
    problems: list[str] = []
    for waiver in waivers:
        name = f"{waiver.id} in {waiver.package}"
        if not waiver.owner.strip():
            problems.append(f"{name}: a waiver needs an owner.")
        if waiver.expires is None:
            problems.append(f"{name}: a waiver needs an end date.")
        elif waiver.expires < today:
            problems.append(f"{name}: the waiver ended on {waiver.expires.isoformat()}.")
    return problems


def gate(found: list[Flaw], waivers: list[Waiver], today: date) -> list[str]:
    """The lines that block the build, in the order of `found`. Empty means the build may go on.

    A flaw blocks when its severity is in BLOCKING and a fixed version exists, unless a valid waiver covers it: the
    same id and the same package, with an owner, and an end date that is today or later.
    "<severity> <id> in <package> <installed>: fixed in <fixed_in>; upgrade it or agree a waiver."
    A flaw with no fix yet never blocks: there is nothing to upgrade to. watch_list names those.
    The same flaw in two targets blocks twice, once for each.
    """
    valid = {
        (waiver.id, waiver.package)
        for waiver in waivers
        if waiver.owner.strip() and waiver.expires is not None and waiver.expires >= today
    }
    return [
        f"{flaw.severity} {flaw.id} in {flaw.package} {flaw.installed}: fixed in {flaw.fixed_in}; "
        "upgrade it or agree a waiver."
        for flaw in found
        if flaw.severity in BLOCKING and flaw.fixed_in and (flaw.id, flaw.package) not in valid
    ]


def watch_list(found: list[Flaw]) -> list[str]:
    """The serious flaws with no fix yet, to check again on every scan: severity in BLOCKING and no fixed version.

    "<severity> <id> in <package> <installed>: no fix yet." in the order of `found`, each id and package once, with
    the first installed version seen (the same package can be found in two targets, at two versions).
    """
    lines: list[str] = []
    seen: set[tuple[str, str]] = set()
    for flaw in found:
        if flaw.severity in BLOCKING and not flaw.fixed_in and (flaw.id, flaw.package) not in seen:
            seen.add((flaw.id, flaw.package))
            lines.append(f"{flaw.severity} {flaw.id} in {flaw.package} {flaw.installed}: no fix yet.")
    return lines


def licences_to_review(sbom: dict[str, Any], allowed: frozenset[str] = ALLOWED_LICENCES) -> list[str]:
    """The packages whose licence the firm has not agreed, from a CycloneDX SBOM (a software bill of materials: the
    list of every package in the image), in its order.

    Each of `components` has a `name`, a `version` and `licenses`, a list whose items hold `license` with an `id`
    (an SPDX identifier) or a `name` (free text), or `expression` (an SPDX expression such as "MIT OR Apache-2.0").
    A package is fine when one of its licences has an `id` in `allowed`, or is a simple expression, only ids joined by
    " OR ", one of which is in `allowed` (an OR lets the firm choose). An expression with " AND ", " WITH " (an
    exception added to a licence) or brackets always goes to review: it can oblige the firm to meet a licence it has
    not agreed, as "GPL-3.0-only AND (MIT OR Apache-2.0)" does. Otherwise:
    - "<name> <version>: no licence recorded." when `licenses` is missing or empty;
    - "<name> <version>: <the licences, joined by ', '> needs a review." otherwise, each licence written as its id,
      its name or its expression, or "an unnamed licence" when it has none.
    """
    lines: list[str] = []
    for component in sbom.get("components") or []:
        label = f"{component['name']} {component['version']}"
        written: list[str] = []
        fine = False
        for item in component.get("licenses") or []:
            if "expression" in item:
                written.append(item["expression"])
                expression = item["expression"]
                simple = not any(word in expression for word in (" AND ", " WITH ", "(", ")"))
                fine = fine or (simple and any(part in allowed for part in expression.split(" OR ")))
            else:
                licence = item["license"]
                written.append(licence.get("id") or licence.get("name") or "an unnamed licence")
                fine = fine or licence.get("id") in allowed
        if not written:
            lines.append(f"{label}: no licence recorded.")
        elif not fine:
            lines.append(f"{label}: {', '.join(written)} needs a review.")
    return lines


if __name__ == "__main__":
    found = flaws(load("trivy-intake.json"))
    waivers = [Waiver.model_validate(item) for item in load("waivers.json")["waivers"]]
    today = date(2027, 1, 18)
    for title, lines in (
        ("Waivers", waiver_problems(waivers, today)),
        ("Gate", gate(found, waivers, today)),
        ("Watch", watch_list(found)),
        ("Licences", licences_to_review(load("sbom-intake.json"))),
    ):
        print(f"{title}:")
        for line in lines or ["nothing"]:
            print(" ", line)
