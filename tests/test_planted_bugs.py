"""Each lesson's tests catch the mistakes a learner is likely to make.

Every case copies a step's solution, plants one bug in its main.py, runs the step's own tests on the copy and expects
them to fail on a check of their own. A planted bug that the tests do not catch is a gap in the specification.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

EXERCISES = Path(__file__).resolve().parents[1] / "course" / "exercises"
# A line of pytest's report for a test that failed on its own check (an assert, pytest.fail or pytest.raises), not
# on an exception from the code: "E   assert ...", "E   AssertionError: ..." or "E   Failed: ...".
CAUGHT = re.compile(r"^E\s+(assert\b|AssertionError\b|Failed:)", re.MULTILINE)

# (step, what the bug is, text in the solution's main.py, the text that replaces it)
PLANTED = [
    (
        "01",
        "line numbers count from 0",
        "enumerate(text.splitlines(), start=1)",
        "enumerate(text.splitlines(), start=0)",
    ),
    (
        "01",
        "a comment inside a continued instruction is kept",
        'if not stripped or stripped.startswith("#"):',
        "if not stripped:",
    ),
    ("01", "every line is its own instruction", "        if not continued:\n", "        if True:\n"),
    ("01", "the keyword keeps its case", "Instruction(start, keyword.upper(), ", "Instruction(start, keyword, "),
    ("01", "only a space ends the keyword, not a tab", ".split(None, 1)", '.split(" ", 1)'),
    ("01", "a registry's port is read as a tag", 'name.split("/")[-1].rpartition(":")', 'name.rpartition(":")'),
    ("01", "an earlier stage is reported as an unpinned image", "if not known and ", "if "),
    (
        "01",
        "a stage is looked up in the case it is written",
        "known = image.lower() in stage_users",
        "known = image in stage_users",
    ),
    ("01", "scratch is reported as an unpinned image", ' and image != "scratch"', ""),
    (
        "01",
        "a flag such as --platform is read as the image",
        'names = [word for word in words if not word.startswith("--")]',
        "names = words",
    ),
    (
        "01",
        "a secret build argument is not reported",
        'elif instruction.keyword == "ARG":',
        'elif instruction.keyword == "ARGS":',
    ),
    ("01", "COPY . is reported even when .dockerignore keeps .env out", " and not excludes_env(dockerignore)", ""),
    (
        "01",
        "ADD of the whole folder is missed",
        'instruction.keyword in {"COPY", "ADD"}',
        'instruction.keyword == "COPY"',
    ),
    ("01", "a source of ./ is missed", 'source in {".", "./"}', 'source == "."'),
    ("01", "the destination is read as a source", "sources = words[:-1]", "sources = words"),
    ("01", "the first matching .dockerignore line decides", "excluded = not keep", "excluded = excluded or not keep"),
    ("01", "a line starting with ! is read as an exclusion", 'keep = pattern.startswith("!")', "keep = False"),
    ("01", "a leading / is kept on a pattern", '.removeprefix("!").removeprefix("/")', '.removeprefix("!")'),
    ("01", "a service on localhost is missed", 'if host in {"127.0.0.1", "localhost"}:', 'if host == "127.0.0.1":'),
    (
        "01",
        "an earlier stage's USER counts for a stage built from an image",
        "user = stage_users[image.lower()] if known else None",
        "user = stage_users[image.lower()] if known else user",
    ),
    (
        "01",
        "a stage built from an earlier stage starts as root",
        "user = stage_users[image.lower()] if known else None",
        "user = None",
    ),
    (
        "01",
        "a stage's user is never recorded",
        "                stage_users[stage] = user\n",
        "                stage_users[stage] = None\n",
    ),
    (
        "01",
        "the first USER decides",
        'user = instruction.arguments.partition(":")[0]',
        'user = user or instruction.arguments.partition(":")[0]',
    ),
    (
        "01",
        "root with a group is not read as root",
        'user = instruction.arguments.partition(":")[0]',
        "user = instruction.arguments",
    ),
    ("01", "user 0 is not read as root", 'user in {"root", "0"}', 'user == "root"'),
    ("02", "$NAME is read as a reference", 'text.startswith("${")', 'text.startswith("$")'),
    ("02", "a reference is read as a secret", ' or text.startswith("${")', ""),
    (
        "02",
        "an opening angle bracket alone is a placeholder",
        '(text.startswith("<") and text.endswith(">"))',
        'text.startswith("<")',
    ),
    ("02", "quotes are not taken off a value", "    if inside is not None:\n        text = inside.strip()\n", ""),
    ("02", "spaces inside the quotes are kept", "text = inside.strip()", "text = inside"),
    ("02", "the whole path is compared, not the file's name", 'name = path.split("/")[-1]', "name = path"),
    (
        "02",
        "a placeholder password in a URL is reported",
        "any(not is_placeholder(password) for password in URL_PASSWORD.findall(line))",
        "URL_PASSWORD.search(line)",
    ),
    (
        "02",
        "only the first password on a line is checked",
        "any(not is_placeholder(password) for password in URL_PASSWORD.findall(line))",
        'not is_placeholder((URL_PASSWORD.findall(line) or ["<none>"])[0])',
    ),
    (
        "02",
        "a secret word anywhere in a name counts",
        'setting.group(1).upper().split("_")[-1] not in SECRET_WORDS',
        "not any(word in setting.group(1).upper() for word in SECRET_WORDS)",
    ),
    ("02", "a lower-case name is missed", 'setting.group(1).upper().split("_")', 'setting.group(1).split("_")'),
    ("02", "a trailing comma is read as part of the value", '.strip().removesuffix(",").strip()', ".strip()"),
    (
        "02",
        "code that reads a secret is reported",
        "if (quoted or word) and not is_placeholder(value):",
        "if not is_placeholder(value):",
    ),
    ("02", "a quoted value with spaces is missed", "if (quoted or word) and not", "if word and not"),
    ("02", "files are reviewed in the order given", "for path in sorted(files):", "for path in files:"),
    (
        "02",
        "the .env finding says to delete the file before changing its values",
        'f"{path}: a .env file is committed; change every value in it at the service that issued it, "\n                    "then delete the file and add .env to .gitignore."',
        'f"{path}: a .env file is committed; delete it, add .env to .gitignore and change every value in it."',
    ),
    (
        "02",
        "the review repeats the line it is about",
        "what = RULES[finding.rule].format(name=finding.name)",
        "what = files[path].splitlines()[finding.line - 1]",
    ),
    ("02", "the setting's name is left out", ".format(name=finding.name)", '.format(name="a setting")'),
    ("01", "uvicorn with no --host is not reported", "if not hosts and _runs_uvicorn(words):", "if False:"),
    (
        "01",
        "uvicorn's default host is reported even when --host names one",
        "if not hosts and _runs_uvicorn(words):",
        "if _runs_uvicorn(words):",
    ),
    ("01", "an empty tag pins an image", ' and tag != ""', ""),
    ("01", "any text after @ counts as a digest", "DIGEST.fullmatch(digest) is not None", "bool(digest)"),
    ("01", "latest in capitals counts as a version", 'tag.lower() != "latest"', 'tag != "latest"'),
    (
        "02",
        ".env.sample and .env.template are reported as committed .env files",
        "name not in EXAMPLE_FILES",
        'name != ".env.example"',
    ),
    ("02", "an inline comment is read as part of the value", 'COMMENT.sub("", setting.group(2))', "setting.group(2)"),
    (
        "02",
        "an unquoted word in Python is read as a literal",
        'word = not path.endswith(".py") and not any(',
        "word = not any(",
    ),
    (
        "01",
        "the tag latest counts as a version",
        '(colon == ":" and tag != "" and tag.lower() != "latest")',
        '(colon == ":" and tag != "")',
    ),
    ("01", "a digest does not pin an image", "return DIGEST.fullmatch(digest) is not None or ", "return "),
    ("01", "the first --host decides", "for host in hosts[-1:]:", "for host in hosts[:1]:"),
    ("02", ".env.example is reported as a committed .env file", " and name not in EXAMPLE_FILES", ""),
    ("02", ".env.production is missed", ' or (name.startswith(".env.") and name not in EXAMPLE_FILES)', ""),
    (
        "02",
        "spaces after a trailing comma keep the comma",
        'setting.group(2)).strip().removesuffix(",").strip()',
        'setting.group(2)).removesuffix(",").strip()',
    ),
    (
        "10",
        "pip and the lock file are left in the final stage",
        '"COPY --from=build /app/packages /app/packages",',
        'f"COPY {spec.lock} .",\n        f"RUN pip install --no-cache-dir -r {spec.lock}",',
    ),
    ("10", "the digest is dropped", 'pinned = f"{spec.base}@{spec.digest}"', "pinned = spec.base"),
    (
        "10",
        "the code belongs to the service's own user, which can change it",
        '"COPY intake/ intake/",',
        'f"COPY --chown={spec.uid} intake/ intake/",',
    ),
    (
        "10",
        "the service listens on 127.0.0.1",
        '"--host", "0.0.0.0", "--port", str(spec.port)',
        '"--host", "127.0.0.1", "--port", str(spec.port)',
    ),
    ("10", "an extra .dockerignore line goes before the rules", "lines.append(line)", "lines.insert(0, line)"),
    (
        "10",
        "the budget is counted in mebibytes, not millions of bytes",
        "budget_mb * 1_000_000",
        "budget_mb * 1_048_576",
    ),
    (
        "10",
        "root with a group is not read as root",
        'if user.partition(":")[0] in {"", "root", "0"}:',
        'if user in {"", "root", "0"}:',
    ),
    (
        "10",
        "a secret setting is named with its value",
        'problems.append(f"the image holds {name} in its environment.")',
        'problems.append(f"the image holds {setting} in its environment.")',
    ),
    (
        "12",
        "the rejected value is printed",
        'message = "is not set" if item["type"] == "missing" else item["msg"]',
        'message = "is not set" if item["type"] == "missing" else f"{item[\'msg\']} (got {item[\'input\']!r})"',
    ),
    (
        "12",
        "the field's name is given instead of the variable the IT team sets",
        'variable = PREFIX + str(item["loc"][0]).upper()',
        'variable = str(item["loc"][0])',
    ),
    (
        "12",
        "staging is not held to UK regions",
        'live = settings.environment != "development"',
        'live = settings.environment == "production"',
    ),
    ("12", "any origin is allowed in production", 'if "*" in settings.allowed_origins:', "if False:"),
    ("12", "debug logs are allowed in production", 'if settings.log_level == "DEBUG":', "if False:"),
    (
        "12",
        "a plain http model host is allowed",
        'settings.model_host.scheme != "https"',
        'settings.model_host.scheme not in {"https", "http"}',
    ),
    (
        "12",
        "only the first broken rule is reported",
        "raise StartupError(problems)",
        "raise StartupError(problems[:1])",
    ),
    ("12", "the service starts with broken rules", "    if problems:\n", "    if False:\n"),
    ("12", "a list that is not JSON is not caught", "except SettingsError as error:", "except ImportError as error:"),
    (
        "14",
        "readiness never runs the checks",
        "results = await readiness(checks, timeout_s)",
        'results = dict.fromkeys(checks, "ok")',
    ),
    ("14", "a check that raises breaks readiness", '        except Exception:\n            return "failed"\n', ""),
    (
        "14",
        "checks run one after another",
        "running = {name: asyncio.ensure_future(one(check)) for name, check in checks.items()}",
        "running = {name: one(check) for name, check in checks.items()}",
    ),
    (
        "14",
        "health fails while draining",
        '    async def healthz() -> dict[str, str]:\n        return {"status": "alive"}',
        '    async def healthz() -> JSONResponse:\n        return JSONResponse({"status": "alive"}, status_code=503 if state.draining else 200)',
    ),
    (
        "14",
        "readiness still reports ready while draining",
        '        if state.draining:\n            return JSONResponse({"status": "draining"}, status_code=503)\n        results',
        "        results",
    ),
    (
        "14",
        "a request that raises stays counted",
        "        try:\n            return await call_next(request)\n        finally:\n            state.in_flight -= 1\n            if state.in_flight == 0:\n                state.idle.set()",
        "        response = await call_next(request)\n        state.in_flight -= 1\n        if state.in_flight == 0:\n            state.idle.set()\n        return response",
    ),
    ("14", "the stop never marks the service as draining", "    state.draining = True\n", ""),
    (
        "16",
        "a flaw with no fix blocks",
        "if flaw.severity in BLOCKING and flaw.fixed_in and",
        "if flaw.severity in BLOCKING and",
    ),
    ("16", "a medium flaw blocks", "if flaw.severity in BLOCKING and flaw.fixed_in and", "if flaw.fixed_in and"),
    (
        "16",
        "a waiver with no end date is accepted",
        "and waiver.expires is not None and waiver.expires >= today",
        "and (waiver.expires is None or waiver.expires >= today)",
    ),
    (
        "16",
        "an expired waiver is accepted",
        "and waiver.expires is not None and waiver.expires >= today",
        "and waiver.expires is not None",
    ),
    ("16", "a waiver with no owner is accepted", "if waiver.owner.strip() and waiver.expires", "if waiver.expires"),
    (
        "16",
        "a waiver that ends today is read as ended",
        "elif waiver.expires < today:",
        "elif waiver.expires <= today:",
    ),
    (
        "16",
        "a waiver covers its flaw in every package",
        "(flaw.id, flaw.package) not in valid",
        "flaw.id not in {pair[0] for pair in valid}",
    ),
    (
        "16",
        "a licence's name is read as its id",
        'fine = fine or licence.get("id") in allowed',
        'fine = fine or (licence.get("id") or licence.get("name")) in allowed',
    ),
    (
        "18",
        "a port with no host is read as safe",
        "return parts[0] if len(parts) == 3 else None",
        'return parts[0] if len(parts) == 3 else "127.0.0.1"',
    ),
    (
        "18",
        "the long form's host_ip is ignored",
        '        host = port.get("host_ip")\n        return str(host) if host else None',
        "        return None",
    ),
    ("18", "IPv6's loopback is not counted", "if host in LOOPBACK:", 'if host == "127.0.0.1":'),
    (
        "18",
        "the list form of depends_on is read as waiting for health",
        'else dict.fromkeys(map(str, depends), "service_started")',
        'else dict.fromkeys(map(str, depends), "service_healthy")',
    ),
    ("18", "an image tagged latest is accepted", 'if not colon or tag == "latest":', "if not colon:"),
    (
        "18",
        "a registry's port is read as an image tag",
        'str(image).split("/")[-1].rpartition(":")',
        'str(image).rpartition(":")',
    ),
    ("10", "the base image's pip is left in the final stage", '        "RUN python -m pip uninstall --yes pip",\n', ""),
    ("10", "a digest with text around it is accepted", 'pattern=rf"^{DIGEST.pattern}$"', "pattern=DIGEST.pattern"),
    (
        "10",
        "a size over the budget is shown at the budget",
        'math.ceil(image["Size"] / 1_000_000)',
        'round(image["Size"] / 1_000_000)',
    ),
    (
        "12",
        "pydantic's error, with its input, is chained to the refusal",
        "raise StartupError(setting_errors(error)) from None",
        "raise StartupError(setting_errors(error)) from error",
    ),
    ("12", "the settings show rejected values in their own errors", ", hide_input_in_errors=True)", ")"),
    (
        "14",
        "readiness does not look at draining again after its checks",
        '        results = await readiness(checks, timeout_s)\n        if state.draining:\n            return JSONResponse({"status": "draining"}, status_code=503)\n',
        "        results = await readiness(checks, timeout_s)\n",
    ),
    (
        "14",
        "anyone may start a drain",
        "if request.client is None or request.client.host not in LOOPBACK:",
        "if False:",
    ),
    (
        "14",
        "a check's own TimeoutError is read as timed out",
        'return "timed out" if limit.expired() else "failed"',
        'return "timed out"',
    ),
    (
        "14",
        "new work is refused while draining",
        "        state.in_flight += 1\n        state.idle.clear()",
        '        if state.draining:\n            return JSONResponse({"status": "draining"}, status_code=503)\n        state.in_flight += 1\n        state.idle.clear()',
    ),
    (
        "14",
        "a stop waits only for the first request",
        "            if state.in_flight == 0:",
        "            if state.in_flight <= 1:",
    ),
    ("16", "an expression with AND or brackets is accepted", "fine = fine or (simple and any(", "fine = fine or (any("),
    ("16", "a flaw found at two versions is watched twice", " and (flaw.id, flaw.package) not in seen", ""),
    (
        "18",
        "a default is read as a reference",
        "REFERENCE.fullmatch(str(value)) is None",
        'not str(value).startswith("$")',
    ),
    (
        "18",
        "a one-shot job is told to wait for health",
        '            if condition == "service_completed_successfully":\n                continue\n',
        "",
    ),
    (
        "18",
        "a disabled healthcheck is accepted",
        'return not check.get("disable") and check.get("test") not in (["NONE"], "NONE")',
        "return True",
    ),
    (
        "10",
        "the user is created after the files it runs",
        'f"RUN useradd --system --uid {spec.uid} --no-create-home app",\n        "RUN python -m pip uninstall --yes pip",\n        "WORKDIR /app",\n        "COPY --from=build /app/packages /app/packages",\n        "COPY intake/ intake/",',
        '"RUN python -m pip uninstall --yes pip",\n        "WORKDIR /app",\n        "COPY --from=build /app/packages /app/packages",\n        "COPY intake/ intake/",\n        f"RUN useradd --system --uid {spec.uid} --no-create-home app",',
    ),
    (
        "14",
        "checks run without a time limit",
        "async with asyncio.timeout(timeout_s) as limit:",
        "async with asyncio.timeout(None) as limit:",
    ),
    (
        "16",
        "an OR expression needs every choice to be allowed",
        'any(part in allowed for part in expression.split(" OR "))',
        'all(part in allowed for part in expression.split(" OR "))',
    ),
    ("18", "a reference is read as a written secret", " and REFERENCE.fullmatch(str(value)) is None", ""),
    (
        "18",
        "a dependency with no healthcheck is accepted",
        "elif not has_healthcheck(services.get(dependency) or {}):",
        "elif False:",
    ),
    (
        "14",
        "the drain returns on its first wake",
        "    while state.in_flight and (left := end - loop.time()) > 0:\n        with contextlib.suppress(TimeoutError):\n            await asyncio.wait_for(state.idle.wait(), left)",
        "    with contextlib.suppress(TimeoutError):\n        await asyncio.wait_for(state.idle.wait(), end - loop.time())",
    ),
    ("14", "an idle drain ends at once", "    await asyncio.sleep(min(settle_s, deadline_s))\n", ""),
    ("14", "the settle time can outlast the deadline", "min(settle_s, deadline_s)", "settle_s"),
    (
        "10",
        "an extra line is checked before its spaces are taken off",
        "        line = raw.strip()\n",
        "        line = raw\n",
    ),
    (
        "12",
        "a refused origin is repeated",
        'f"INTAKE_ALLOWED_ORIGINS: origin {number} is not https."',
        'f"INTAKE_ALLOWED_ORIGINS: {origin} is not https."',
    ),
    ("18", "a password in a URL is missed when the name is not a secret's", "or url_secret):", "):"),
    (
        "18",
        "a referenced password in a URL counts as written",
        "any(REFERENCE.fullmatch(password.group(1)) is None for password in passwords)",
        "any(True for password in passwords)",
    ),
    (
        "12",
        "a refused region is repeated",
        'f"INTAKE_REGION: is not a UK region',
        'f"INTAKE_REGION: {settings.region} is not a UK region',
    ),
    (
        "14",
        "the stop returns before the work in flight finishes",
        "    while state.in_flight and (left := end - loop.time()) > 0:",
        "    while False and (left := end - loop.time()) > 0:",
    ),
    (
        "10",
        "an extra line lets .env back in",
        "if line and line not in lines and not lets_env_in:",
        "if line and line not in lines:",
    ),
    (
        "10",
        "an extra .dockerignore line is added twice",
        "if line and line not in lines and not lets_env_in:",
        "if line and not lets_env_in:",
    ),
    (
        "14",
        "the drain route answers before the drain is over",
        "left = await drain(state, drain_s, settle_s)",
        "asyncio.ensure_future(drain(state, drain_s, settle_s))\n        left = 0",
    ),
    ("14", "the drain token is never checked", "if drain_token is not None and (", "if False and ("),
    (
        "14",
        "a drain with no token header passes the token check",
        "given is None or not secrets.compare_digest",
        "given is not None and not secrets.compare_digest",
    ),
    (
        "14",
        "the deadline starts after the settle time",
        "    end = loop.time() + deadline_s\n    await asyncio.sleep(min(settle_s, deadline_s))\n",
        "    await asyncio.sleep(min(settle_s, deadline_s))\n    end = loop.time() + deadline_s\n",
    ),
    (
        "14",
        "the drain route ignores the app's settle time",
        "left = await drain(state, drain_s, settle_s)",
        "left = await drain(state, drain_s)",
    ),
    (
        "14",
        "a prefix of the token passes the token check",
        "given is None or not secrets.compare_digest(given.encode(), drain_token.encode())",
        "given is None or not drain_token.startswith(given)",
    ),
    (
        "18",
        "only the first URL in a value is checked",
        "passwords = URL_PASSWORD.finditer(str(value)) if written else iter(())",
        "passwords = iter([m] if written and (m := URL_PASSWORD.search(str(value))) else [])",
    ),
    (
        "18",
        "a query or fragment can stand in for a user name",
        'URL_PASSWORD = re.compile(rf"://(?:{PIECE}|[^/?#@\\s:$])*:((?:{PIECE}|[^/?#@\\s$])+)@")',
        'URL_PASSWORD = re.compile(rf"://(?:{PIECE}|[^/@\\s:$])*:((?:{PIECE}|[^/@\\s$])+)@")',
    ),
    (
        "10",
        "a password in a URL in the image's environment is missed",
        " or URL_PASSWORD.search(value):",
        ":",
    ),
    (
        "14",
        "an empty drain token is accepted",
        '    if drain_token == "":\n        raise ValueError',
        "    if False:\n        raise ValueError",
    ),
    (
        "18",
        "a Compose reference's ? is read as the end of a URL's user name",
        'URL_PASSWORD = re.compile(rf"://(?:{PIECE}|[^/?#@\\s:$])*:((?:{PIECE}|[^/?#@\\s$])+)@")',
        'URL_PASSWORD = re.compile(r"://[^/?#@\\s:]*:([^/?#@\\s]+)@")',
    ),
    (
        "18",
        "Compose's $$ is not read as one piece, so a { after it hides the URL",
        'PIECE = r"\\$\\$|\\$\\{[^}]*\\}|\\$(?!\\{)"',
        'PIECE = r"\\$\\{[^}]*\\}|\\$(?!\\{)"',
    ),
    (
        "18",
        "a bare $ in a URL's user name hides the password after it",
        'PIECE = r"\\$\\$|\\$\\{[^}]*\\}|\\$(?!\\{)"',
        'PIECE = r"\\$\\$|\\$\\{[^}]*\\}"',
    ),
]


@pytest.mark.parametrize(("step", "bug", "old", "new"), PLANTED, ids=[f"{step}: {bug}" for step, bug, _, _ in PLANTED])
def test_the_steps_tests_catch_the_planted_bug(step, bug, old, new, tmp_path):
    copy = tmp_path / step
    shutil.copytree(EXERCISES / step / "solution", copy, ignore=shutil.ignore_patterns("__pycache__", ".*"))
    source = (copy / "main.py").read_text(encoding="utf-8")
    assert source.count(old) == 1, f"the text to replace is not in the solution once: {old!r}"
    (copy / "main.py").write_text(source.replace(old, new), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short"],
        cwd=copy,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 1, f"{step}: the tests pass with the bug '{bug}':\n{result.stdout[-2000:]}"
    # Caught means a test's own check failed. A test that only crashes on the bug proves nothing about the
    # specification.
    assert CAUGHT.search(result.stdout), f"{step}: the bug '{bug}' only crashes the tests:\n{result.stdout[-2000:]}"
