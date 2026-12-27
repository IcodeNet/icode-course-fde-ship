"""The packages the course installs are pinned once, in pyproject.toml, and every other copy of a version agrees."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pinned():
    dependencies = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    pins = dict(re.fullmatch(r"([a-z0-9-]+)==([0-9.]+)", dependency).groups() for dependency in dependencies)
    assert len(pins) == len(dependencies), "pin every direct dependency exactly, with =="
    return pins


def test_requirements_lock_pins_the_same_versions():
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    for name, version in pinned().items():
        assert re.search(rf"^{name}=={re.escape(version)}(?=\s|$)", lock, re.MULTILINE), (
            f"{name} {version} is not locked"
        )


def test_the_doctor_checks_only_pinned_libraries():
    source = (ROOT / "course/icode/python-env.mjs").read_text(encoding="utf-8")
    block = re.search(r"export const LIBRARIES = \{(.*?)\};", source, re.DOTALL).group(1)
    names = re.findall(r'^\s*"?([a-z0-9-]+)"?:', block, re.MULTILINE)
    assert names and set(names) <= set(pinned())


def test_the_root_project_is_no_uv_workspace():
    # A workspace here would make `uv init` in a learner's step folder join it (course 1's step 1.1 explains why).
    assert "workspace" not in tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8")).get("tool", {}).get(
        "uv", {}
    )
