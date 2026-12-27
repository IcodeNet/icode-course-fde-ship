"""Checks that the course's Python environment holds the packages requirements.lock pins, at those versions.

`pip install -r requirements.lock` checks the hash (a fingerprint of the file) of every package it downloads. A package
that is already installed at the pinned version is not downloaded, so pip trusts it as it is. Set-up and the doctor
therefore run this check as well. It reads the lock, keeps the packages that apply to this computer (a line such as
`colorama==0.4.6 ; sys_platform == 'win32'` applies on Windows only), and fails when one of them is missing or at
another version. Then it runs `pip check`, which fails when an installed package's own requirements are not met.

What it cannot do: re-check the hashes of files that are already installed, because pip keeps no copy of the file it
downloaded. To reinstall everything from the hashed lock, delete the course/.venv folder and run `npm run setup` again.

Usage: python lock_check.py <path to requirements.lock>
Prints one line per problem and exits 1, or prints "ok" and exits 0. A package installed that the lock does not list
(one the learner added) is named on a "note" line and does not fail the check.
"""

import importlib.metadata as metadata
import re
import subprocess
import sys
from pathlib import Path

try:
    from packaging.markers import Marker
    from packaging.utils import canonicalize_name
    from packaging.version import Version
except ImportError:  # pip carries its own copy of packaging, so the check runs before the lock's packaging is installed
    from pip._vendor.packaging.markers import Marker
    from pip._vendor.packaging.utils import canonicalize_name
    from pip._vendor.packaging.version import Version

# One pinned package: its name, its version after "==", and the optional condition after ";" that says where it applies.
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?==([^\s;\\]+)\s*(?:;\s*([^\\#]+?))?\s*\\?\s*$")
# Installed with the environment itself, not from the lock.
OWN = {"pip"}


def pins(text):
    """The lock's packages that apply to this computer: {normalised name: (name as written, version)}."""
    found = {}
    for line in text.splitlines():
        match = PIN.match(line)
        if not match:
            continue
        name, version, condition = match.groups()
        if condition and not Marker(condition).evaluate():
            continue
        found[canonicalize_name(name)] = (name, version)
    return found


def problems(lock_text):
    """(problems, notes): what fails the check, and the packages installed that the lock does not list."""
    wanted = pins(lock_text)
    installed = {canonicalize_name(d.metadata["Name"]): d.version for d in metadata.distributions()}
    failures = []
    for key, (name, version) in sorted(wanted.items()):
        have = installed.get(key)
        if have is None:
            failures.append(f"{name} {version} is not installed")
        elif Version(have) != Version(version):
            failures.append(f"{name} is {have}, and requirements.lock pins {version}")
    notes = [
        f"{key} {installed[key]} is installed and requirements.lock does not list it"
        for key in sorted(installed)
        if key not in wanted and key not in OWN
    ]
    return failures, notes


def main(argv):
    if len(argv) != 2:
        print("Usage: python lock_check.py <path to requirements.lock>")
        return 2
    failures, notes = problems(Path(argv[1]).read_text(encoding="utf-8"))
    check = subprocess.run([sys.executable, "-m", "pip", "check"], capture_output=True, text=True)
    if check.returncode != 0:
        # Every failed `pip check` fails the check, also one that says nothing on stdout (no pip, for example).
        lines = [line for line in check.stdout.splitlines() if line.strip()]
        lines = lines or [line for line in check.stderr.splitlines() if line.strip()][-3:]
        stopped = f"pip check stopped with exit status {check.returncode}"
        failures += [f"pip check: {line}" for line in lines] or [stopped]
    for line in failures:
        print(line)
    for line in notes:
        print(f"note  {line}")
    if not failures:
        print("ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
