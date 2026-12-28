"""Tests for step 1.4. Recorded, invented reports only: no Docker, no scanner, no network."""

from datetime import date

import pytest
from pydantic import ValidationError

from main import Flaw, Waiver, flaws, gate, licences_to_review, load, waiver_problems, watch_list

TODAY = date(2027, 1, 18)


def flaw(id="CVE-2099-1", package="libssl3", severity="CRITICAL", fixed_in="3.0.18-1", target="os"):
    return Flaw(id=id, package=package, installed="3.0.17-1", fixed_in=fixed_in, severity=severity, target=target)


def waiver(id="CVE-2099-1", package="libssl3", owner="IT manager", expires=date(2027, 2, 1)):
    return Waiver(id=id, package=package, owner=owner, reason="agreed in the change meeting", expires=expires)


def block(f):
    return f"{f.severity} {f.id} in {f.package} {f.installed}: fixed in {f.fixed_in}; upgrade it or agree a waiver."


# flaws: a Trivy report read into flaws.


def test_the_recorded_report_has_five_flaws_in_order():
    found = flaws(load("trivy-intake.json"))
    assert [(f.id, f.package, f.severity, f.fixed_in) for f in found] == [
        ("CVE-2099-10001", "libssl3", "CRITICAL", "3.0.18-1"),
        ("CVE-2099-10002", "zlib1g", "HIGH", ""),
        ("CVE-2099-10003", "libc6", "MEDIUM", "2.36-10"),
        ("CVE-2099-20001", "starlette", "HIGH", "1.11.2"),
        ("CVE-2099-20002", "h11", "HIGH", "0.16.1"),
    ]
    assert found[0].target == "acme-law/intake:1.0.0 (debian 12.13)" and found[3].target == "Python"
    assert found[1].installed == "1:1.2.13"


def test_a_report_with_no_results_or_no_vulnerabilities_has_no_flaws():
    assert flaws({}) == []
    assert flaws({"Results": None}) == []
    assert flaws({"Results": [{"Target": "Python"}, {"Target": "os", "Vulnerabilities": None}]}) == []


def test_a_fixed_version_of_null_is_no_fix():
    report = {
        "Results": [
            {
                "Target": "os",
                "Vulnerabilities": [
                    {
                        "VulnerabilityID": "CVE-2099-9",
                        "PkgName": "zlib1g",
                        "InstalledVersion": "1",
                        "FixedVersion": None,
                        "Severity": "HIGH",
                    }
                ],
            }
        ]
    }
    assert flaws(report)[0].fixed_in == ""


# waiver_problems: an exception needs an owner and an end.


def test_a_good_waiver_and_one_that_ends_today_have_no_problems():
    assert waiver_problems([waiver(), waiver(expires=TODAY)], TODAY) == []


def test_each_problem_of_a_waiver_is_named_in_order():
    assert waiver_problems(
        [waiver(owner="  ", expires=None), waiver(id="CVE-2099-2", expires=date(2027, 1, 17))], TODAY
    ) == [
        "CVE-2099-1 in libssl3: a waiver needs an owner.",
        "CVE-2099-1 in libssl3: a waiver needs an end date.",
        "CVE-2099-2 in libssl3: the waiver ended on 2027-01-17.",
    ]


def test_the_recorded_waivers_have_one_bad_one():
    waivers = [Waiver.model_validate(item) for item in load("waivers.json")["waivers"]]
    assert waiver_problems(waivers, TODAY) == [
        "CVE-2099-10001 in libssl3: a waiver needs an owner.",
        "CVE-2099-10001 in libssl3: a waiver needs an end date.",
    ]


def test_a_waiver_must_say_when_it_ends_even_if_it_is_null():
    with pytest.raises(ValidationError):
        Waiver.model_validate({"id": "x", "package": "y", "owner": "z", "reason": "r"})


# gate: what blocks the build.


def test_a_serious_flaw_with_a_fix_blocks():
    for severity in ("CRITICAL", "HIGH"):
        f = flaw(severity=severity)
        assert gate([f], [], TODAY) == [block(f)]


def test_a_lesser_flaw_or_one_with_no_fix_does_not_block():
    found = [flaw(severity="MEDIUM"), flaw(severity="LOW"), flaw(severity="UNKNOWN"), flaw(fixed_in="")]
    assert gate(found, [], TODAY) == []


def test_a_valid_waiver_covers_only_its_own_flaw_in_its_own_package():
    covered, other_id, other_package = flaw(), flaw(id="CVE-2099-2"), flaw(package="libssl-dev")
    assert gate([covered, other_id, other_package], [waiver()], TODAY) == [block(other_id), block(other_package)]


def test_a_waiver_with_no_owner_no_end_or_an_end_in_the_past_covers_nothing():
    f = flaw()
    for bad in (waiver(owner=""), waiver(owner=" "), waiver(expires=None), waiver(expires=date(2027, 1, 17))):
        assert gate([f], [bad], TODAY) == [block(f)], bad
    assert gate([f], [waiver(expires=TODAY)], TODAY) == []


def test_the_same_flaw_in_two_targets_blocks_twice():
    assert gate([flaw(target="os"), flaw(target="Python")], [], TODAY) == [block(flaw())] * 2


def test_the_recorded_image_is_blocked_by_two_flaws():
    waivers = [Waiver.model_validate(item) for item in load("waivers.json")["waivers"]]
    assert gate(flaws(load("trivy-intake.json")), waivers, TODAY) == [
        "CRITICAL CVE-2099-10001 in libssl3 3.0.17-1: fixed in 3.0.18-1; upgrade it or agree a waiver.",
        "HIGH CVE-2099-20001 in starlette 1.11.1: fixed in 1.11.2; upgrade it or agree a waiver.",
    ]
    later = date(2027, 3, 1)
    assert len(gate(flaws(load("trivy-intake.json")), waivers, later)) == 3


# watch_list: serious flaws with no fix yet.


def test_a_flaw_found_at_two_versions_is_watched_once_with_the_first():
    first = flaw(fixed_in="", target="os")
    second = Flaw(
        id="CVE-2099-1", package="libssl3", installed="3.0.16-2", fixed_in="", severity="CRITICAL", target="x"
    )
    assert watch_list([first, second]) == ["CRITICAL CVE-2099-1 in libssl3 3.0.17-1: no fix yet."]


def test_serious_flaws_with_no_fix_are_watched_once_each():
    found = [flaw(fixed_in=""), flaw(fixed_in="", target="Python"), flaw(id="CVE-2099-2", severity="HIGH", fixed_in="")]
    assert watch_list(found) == [
        "CRITICAL CVE-2099-1 in libssl3 3.0.17-1: no fix yet.",
        "HIGH CVE-2099-2 in libssl3 3.0.17-1: no fix yet.",
    ]


def test_fixable_or_lesser_flaws_are_not_watched():
    assert watch_list([flaw(), flaw(severity="MEDIUM", fixed_in="")]) == []
    assert watch_list(flaws(load("trivy-intake.json"))) == ["HIGH CVE-2099-10002 in zlib1g 1:1.2.13: no fix yet."]


# licences_to_review: what the firm has not agreed to ship.


def test_the_recorded_sbom_has_three_packages_to_review():
    assert licences_to_review(load("sbom-intake.json")) == [
        "acme-pdf-tools 2.1.0: Acme Commercial Licence needs a review.",
        "acme-copyleft 0.4.0: AGPL-3.0-only needs a review.",
        "acme-unknown 0.0.9: no licence recorded.",
    ]


def component(*licences):
    return {"components": [{"name": "pkg", "version": "1.0", "licenses": list(licences)}]}


def test_an_or_expression_is_fine_when_one_choice_is_allowed_and_an_and_is_not():
    assert licences_to_review(component({"expression": "GPL-3.0-only OR MIT"})) == []
    assert licences_to_review(component({"expression": "GPL-3.0-only OR AGPL-3.0-only"})) == [
        "pkg 1.0: GPL-3.0-only OR AGPL-3.0-only needs a review."
    ]
    for expression in (
        "GPL-3.0-only AND MIT",
        "GPL-3.0-only AND (MIT OR Apache-2.0 OR ISC)",
        "(MIT OR GPL-3.0-only)",
        "MIT OR Apache-2.0 WITH LLVM-exception",
        "MIT AND GPL-3.0-only OR ISC",
        "MIT OR GPL-3.0-only)",
    ):
        assert licences_to_review(component({"expression": expression})) == [f"pkg 1.0: {expression} needs a review."]


def test_one_allowed_licence_among_several_is_enough_and_all_are_named_when_none_is():
    assert licences_to_review(component({"license": {"id": "GPL-2.0-only"}}, {"license": {"id": "MIT"}})) == []
    assert licences_to_review(
        component({"license": {"id": "GPL-2.0-only"}}, {"license": {"name": "Custom"}}, {"expression": "EPL-2.0"})
    ) == ["pkg 1.0: GPL-2.0-only, Custom, EPL-2.0 needs a review."]


def test_an_allowed_licence_counts_whichever_comes_first():
    assert licences_to_review(component({"license": {"id": "MIT"}}, {"expression": "GPL-3.0-only"})) == []
    assert (
        licences_to_review(component({"expression": "MIT OR GPL-3.0-only"}, {"license": {"id": "AGPL-3.0-only"}})) == []
    )


def test_a_name_that_matches_an_allowed_id_is_not_the_id():
    assert licences_to_review(component({"license": {"name": "MIT"}})) == ["pkg 1.0: MIT needs a review."]


def test_a_licence_with_neither_id_nor_name_is_unnamed():
    assert licences_to_review(component({"license": {}}, {"license": {"id": "GPL-2.0-only"}})) == [
        "pkg 1.0: an unnamed licence, GPL-2.0-only needs a review."
    ]


def test_an_empty_licence_list_or_no_components():
    assert licences_to_review(component()) == ["pkg 1.0: no licence recorded."]
    assert licences_to_review({}) == []


def test_the_allowed_list_can_be_the_firms_own():
    sbom = component({"license": {"id": "MPL-2.0"}})
    assert licences_to_review(sbom, frozenset({"MPL-2.0"})) == []
    assert licences_to_review(sbom) == ["pkg 1.0: MPL-2.0 needs a review."]
