# What is inside the image

## Concept

Step 1.3 made the service behave well on the platform. The firm's IT team now asks the question every security review asks of an image: *what is inside it, and is any of it known to be broken?* The intake image holds dozens of operating-system packages from its Debian base and dozens of Python packages, and nobody on the team chose most of them. This step reads the two documents a build produces to answer that: a scanner's report of known flaws, and the list of every package with its licence. It turns them into a gate that the build must pass.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**A known flaw has a number.** A flaw in a published package is given a CVE id (Common Vulnerabilities and Exposures, such as `CVE-2024-…`; [the CVE programme](https://www.cve.org/) assigns them) and a severity. A scanner such as [Trivy](https://trivy.dev/) compares every package in an image against databases of these flaws, and prints a JSON report: one result per **target** (the operating system's packages, the Python packages) with its vulnerabilities, each with the package, the installed version, the severity (`UNKNOWN`, `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`) and, when one exists, the **fixed version**. The recorded report in this step is invented: its ids use the year 2099, which no real id uses.

**Block what you can fix.** A gate that fails on every flaw is switched off within a week, so the firm's rule is narrower:

- a `CRITICAL` or `HIGH` flaw **with a fixed version** blocks the build: upgrade the package, or rebuild on a newer base image;
- a serious flaw **with no fix yet** does not block, because there is nothing to upgrade to; it goes on a **watch list**, checked on every scan, so nobody forgets it;
- lesser flaws are reported by the scanner and do not block.

**A waiver is a decision with a name and a date.** Sometimes a fix cannot ship yet: the flaw is in a part the service never uses, or the upgrade breaks something. Then a person agrees a **waiver** for that flaw in that package: who agreed it (the **owner**), why, and until when. A waiver with no owner is nobody's decision, and one with no end date never gets looked at again, so the gate treats both as no waiver at all, and says so. A waiver that ends today still holds today.

**What else is inside: the SBOM.** An SBOM (software bill of materials) lists every package in the image with its version and licence; [CycloneDX](https://cyclonedx.org/) is one standard JSON form of it, and scanners such as Trivy can write one. The firm's IT team has agreed a list of licences it may ship, by their [SPDX identifiers](https://spdx.org/licenses/) (the standard short names, such as `MIT` or `Apache-2.0`). A package under any other licence, or with none recorded, goes to a person for review: a licence such as the AGPL (the GNU Affero General Public License) can oblige the firm to publish its own code, and a commercial licence may not cover the firm. An SPDX expression `A OR B` lets the firm choose either, so one allowed choice is enough. An expression with `AND` (both at once), `WITH` (an exception added to a licence) or brackets always goes to review, because it can oblige the firm to meet a licence it has not agreed: `GPL-3.0-only AND (MIT OR Apache-2.0)` needs the GPL whatever is chosen inside the brackets. This is a list for review, not legal advice.

## Check questions

```question
id: no-fix-no-block
prompt: A HIGH flaw in zlib1g has no fixed version yet. What does the gate do?
options:
  - Block the build until a fix exists
  - Let the build through and put the flaw on the watch list, to check on every scan
  - Ignore it for ever
answer: Let the build through and put the flaw on the watch list, to check on every scan
explanation: >-
  Blocking would stop every release, including the ones that fix other flaws, with nothing anyone can do. The watch
  list keeps it visible until a fix appears; then it blocks like any other.
```

```question
id: waiver-no-date
prompt: The pilot team added a waiver for a CRITICAL flaw in libssl3, with no owner and no end date. Why does the gate ignore it?
options:
  - Because CRITICAL flaws can never be waived
  - Because a waiver nobody owns and that never ends is not a decision anyone made, and would never be looked at again
  - Because waivers are only for HIGH flaws
answer: Because a waiver nobody owns and that never ends is not a decision anyone made, and would never be looked at again
explanation: >-
  A waiver is accepted risk. Someone has to accept it, by name, for a limited time. waiver_problems says what is
  missing, so the team can fix the waiver or the package.
```

```question
id: same-id-other-package
prompt: A waiver covers CVE-2099-1 in libssl3. The same id is reported in libssl-dev. Is it covered?
options:
  - Yes, the id is the same
  - No, a waiver covers one flaw in one package, and the other package was never judged
answer: No, a waiver covers one flaw in one package, and the other package was never judged
explanation: >-
  The reason for a waiver (the vulnerable part is never used, say) is about one package in this image. Another package
  with the same flaw needs its own decision.
```

```question
id: or-licence
prompt: In your own words, why is "GPL-3.0-only OR MIT" fine for the firm when "GPL-3.0-only AND MIT" needs a review?
answer: >-
  OR means the firm may choose either licence, and it can choose MIT, which it has agreed. AND means it must meet both,
  including the GPL's conditions, which it has not agreed.
explanation: >-
  An SPDX expression is read like logic: OR is a choice, AND is both at once.
```

## Hands-on

`main.py` gives you `Flaw`, `Waiver`, `BLOCKING`, `ALLOWED_LICENCES` and `load`, which reads the recorded files: `trivy-intake.json` (a Trivy report), `waivers.json` (the agreed waivers) and `sbom-intake.json` (a CycloneDX SBOM). Write five functions, and read `test_main.py` first:

- `flaws(report)` reads every flaw from a Trivy report, with no fixed version as `""`.
- `waiver_problems(waivers, today)` says what is wrong with each waiver: no owner, no end date, or an end in the past.
- `gate(found, waivers, today)` lists the flaws that block the build.
- `watch_list(found)` lists the serious flaws with no fix yet, once each.
- `licences_to_review(sbom, allowed)` lists the packages whose licence the firm has not agreed.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/16`): two flaws block the intake image, one is watched, the pilot's waiver is no waiver, and three packages need a licence review.

**If you have Docker (optional).** [Trivy](https://trivy.dev/) runs as a container, pinned like any image (`aquasec/trivy:<version>@sha256:<digest>`, with the digest from `docker buildx imagetools inspect`). To scan an image on this computer it needs this computer's Docker: `docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:<version>@sha256:<digest> image --format json acme-law/intake:dev`. Mounting the socket gives that container control of Docker on this computer, so only do it with an image you have pinned. Without the socket, save the image to a file and scan the file: `docker save acme-law/intake:dev -o intake.tar`, then `docker run --rm -v "$PWD:/scan" aquasec/trivy:<version>@sha256:<digest> image --input /scan/intake.tar --format json`, where `/scan` is the folder inside the Trivy container where this folder appears. `--format cyclonedx` writes an SBOM instead. Trivy downloads its flaw database the first time, and no test needs it.

## Recap and next

You can read a scanner's report and an SBOM, block the serious flaws that have a fix, keep the rest on a watch list, hold waivers to an owner and an end date, and send unagreed licences for review. **Next:** step 1.5. One container is not the whole system: the service needs its database and the cloud services it calls, on a laptop, safely.
