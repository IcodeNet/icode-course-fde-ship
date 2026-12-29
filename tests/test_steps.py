"""The shape of every step: shared tests and given files, starters that say "Not implemented", module blocks and
recaps, sizes, invented given files, and no secrets."""

import ast
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXERCISES = ROOT / "course" / "exercises"
HANDS_ON = sorted(path.name for path in EXERCISES.iterdir() if (path / "problem" / "test_main.py").exists())
# Each file in a step stays under this size, so the workshop's editor and the engine's checks handle it.
MAX_FILE_BYTES = 100_000
# Text that looks like a real key or token: Anthropic keys start "sk-ant-", OpenAI keys "sk-", GitHub tokens "ghp_" or
# "github_pat_", and a signed JWT is three base64url parts that start "eyJ". Test placeholders are short on purpose.
KEY_PATTERN = re.compile(
    r"sk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|eyJ[\w-]{20,}\.eyJ[\w-]{20,}\.[\w-]{20,}"
)
# The only password a file may hold in a URL: the invented one in step 0.2's pilot.json and tests, on a host under
# example (which never resolves); the word "password" itself, where a lesson shows scheme://user:password@host; or a
# placeholder, <password> or ${DB_PASSWORD}, which lessons teach is not a secret.
INVENTED_PASSWORD = "acme-demo-not-a-real-password"
# The user name and the password hold no `?` or `#`, and the host ends at them: those start a URL's query and fragment.
# A Compose interpolation (${DB_USER:?set it}) and Compose's `$$` are read whole first, as step 1.5 reads them, so their
# `:` and `?` do not end the user name.
PIECE = r"\$\$|\$\{[^}]*\}|\$(?!\{)"
CONNECTION_WITH_PASSWORD = re.compile(rf"://(?:{PIECE}|[^\s/:@?#\"'$])*:((?:{PIECE}|[^\s/@?#\"'$])+)@([^\s/:?#\"']+)")


def course():
    return json.loads((ROOT / "course" / "course.json").read_text(encoding="utf-8"))


def listed_steps():
    return [step for module in course()["modules"] for exercise in module["exercises"] for step in exercise["steps"]]


def lab(step):
    return json.loads((EXERCISES / step / "lab.json").read_text(encoding="utf-8"))


def test_every_listed_step_that_is_not_a_recap_has_tests():
    recaps = [step for step in listed_steps() if lab(step).get("isRecap")]
    assert sorted(set(listed_steps()) - set(recaps)) == HANDS_ON


def test_each_module_owns_its_block_of_ids_and_ends_with_its_recap():
    for number, module in enumerate(course()["modules"]):
        steps = [step for exercise in module["exercises"] for step in exercise["steps"]]
        assert module["title"].startswith(f"Module {number} · ")
        # Only written modules are listed; a module not yet written is described in the course plan.
        title = module["title"].lower()
        assert steps and "planned" not in title and "coming soon" not in title, module["title"]
        assert all(step[0] == str(number) for step in steps), module["title"]
        assert steps == sorted(steps) and steps[-1] == f"{number}9", module["title"]
        assert lab(steps[-1]).get("isRecap") is True


def test_every_step_folder_is_listed():
    folders = sorted(path.name for path in EXERCISES.iterdir() if path.is_dir() and not path.name.startswith("."))
    assert folders == sorted(listed_steps())


@pytest.mark.parametrize("step", HANDS_ON)
def test_problem_and_solution_share_their_tests_and_given_files(step):
    problem, solution = EXERCISES / step / "problem", EXERCISES / step / "solution"
    assert sorted(path.name for path in problem.iterdir() if path.is_file()) == sorted(
        path.name for path in solution.iterdir() if path.is_file()
    )
    for path in problem.iterdir():
        if path.is_file() and path.name != "main.py":
            assert path.read_bytes() == (solution / path.name).read_bytes(), f"{step}: {path.name}"


# The functions the learner writes in each step. Every other function in a starter is given, and is the same as in the
# solution. A new step adds its line here.
LEARNER_FUNCTIONS = {
    "01": ["instructions", "is_pinned", "excludes_env", "dockerfile_problems"],
    "02": ["is_placeholder", "find_secrets", "review"],
    "10": ["render_dockerfile", "render_dockerignore", "image_problems"],
    "12": ["setting_errors", "rule_problems", "startup"],
    "14": ["readiness", "make_app", "drain"],
    "16": ["flaws", "waiver_problems", "gate", "watch_list", "licences_to_review"],
    "18": ["published_host", "port_problems", "environment_problems", "compose_problems"],
    "20": ["upstream", "pin_problems", "permission_problems", "pull_request_target_problems", "order_problems"],
    "22": ["string_like", "condition_holds", "trusts", "policy_problems", "credential_matches"],
    "24": ["environment_problems", "promotion_problems", "promotion_refusal"],
    "26": ["running", "last_good", "rollback_command"],
    "28": ["gate_problems", "simulate", "deploy_refusal"],
    "30": ["fetch", "cached", "load_secrets", "child_environment"],
    "32": ["start_rotation", "finish_rotation", "revoke_refusal"],
    "34": ["uk_phone", "phones", "redact", "scrub"],
    "36": ["commits_in", "scan_commits", "allowlist_problems", "gate"],
    "40": ["find_key", "signing_key", "check_token", "bearer_token", "challenge"],
    "42": ["roles", "allowed", "decision", "table_problems"],
    "44": ["pkce_pair", "start_sign_in", "finish_sign_in", "session_cookie"],
    "46": ["token_request", "service_token", "cms_headers"],
    "48": ["entry_hash", "record", "verify"],
    "50": ["kind", "changes", "variables", "destroy_problems"],
    "52": ["resource_regions", "model_problem", "residency_problems"],
    "54": ["ports", "way_in", "ingress_problems", "exposure_problems"],
    "56": ["allow_list_problems", "egress_problems", "call_problems"],
    "58": ["key_of", "encryption_problems", "deletion_date", "due_for_deletion"],
    "60": ["hours_in", "resource_cost", "model_cost", "estimate"],
    "62": ["alerts", "alert_problems", "budget_problems"],
    "64": ["forecast", "is_spike", "play", "scenario_problems"],
    "66": ["dispatch_inputs", "command_problems", "runbook_problems"],
    "68": ["drill_problems", "is_firms", "handover_problems"],
    "70": ["flow_problems", "data_map_problems"],
    "71": ["grounding_problems", "intake_form", "extract"],
    "72": ["image_problems", "upstream", "pipeline_problems"],
    "73": ["model_key", "access", "can_read"],
    "74": ["entries_for", "record", "log_problems"],
    "75": ["residency_problems", "boundary_problems"],
    "76": ["budget_amount", "budget_problems"],
    "77": ["out_of_step", "open_items"],
}


def functions(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def only_raises_not_implemented(node, name):
    body = node.body[1:] if ast.get_docstring(node) is not None else node.body
    if len(body) != 1 or not isinstance(body[0], ast.Raise):
        return False
    call = body[0].exc
    return (
        isinstance(call, ast.Call)
        and getattr(call.func, "id", None) == "NotImplementedError"
        and len(call.args) == 1
        and isinstance(call.args[0], ast.Constant)
        and call.args[0].value == f"Not implemented: {name}"
    )


def test_every_hands_on_step_names_its_learner_functions():
    assert sorted(LEARNER_FUNCTIONS) == HANDS_ON


@pytest.mark.parametrize("step", HANDS_ON)
def test_every_learner_function_in_the_starter_only_says_not_implemented(step):
    starter = functions(EXERCISES / step / "problem" / "main.py")
    solution = functions(EXERCISES / step / "solution" / "main.py")
    for name in LEARNER_FUNCTIONS[step]:
        assert name in starter and name in solution, f"{step}: {name}"
        assert only_raises_not_implemented(starter[name], name), f"{step}: {name} in the starter"
        assert not only_raises_not_implemented(solution[name], name), f"{step}: {name} in the solution"
    # Every other function is given: the same in the starter and the solution.
    for name, node in starter.items():
        if name not in LEARNER_FUNCTIONS[step]:
            assert not only_raises_not_implemented(node, name), f"{step}: {name} is a stub but not a learner function"
            assert ast.dump(node) == ast.dump(solution[name]), f"{step}: the given {name} differs from the solution"


def test_the_stub_check_tells_a_stub_from_a_solution():
    stub = ast.parse('def f():\n    """Doc."""\n    raise NotImplementedError("Not implemented: f")\n').body[0]
    done = ast.parse('def f():\n    """Doc."""\n    return 1\n').body[0]
    wrong_name = ast.parse('def f():\n    raise NotImplementedError("Not implemented: g")\n').body[0]
    assert only_raises_not_implemented(stub, "f")
    assert not only_raises_not_implemented(done, "f") and not only_raises_not_implemented(wrong_name, "f")


@pytest.mark.parametrize("step", HANDS_ON)
def test_every_lab_runs_python(step):
    assert lab(step)["runtime"] == "python" and lab(step)["entry"] == "main.py"


def test_every_file_in_a_step_is_under_the_size_limit():
    for path in EXERCISES.rglob("*"):
        if path.is_file() and not any(part.startswith((".", "__")) for part in path.relative_to(EXERCISES).parts):
            assert path.stat().st_size < MAX_FILE_BYTES, path.relative_to(ROOT)


def text_files():
    for folder in ("course/exercises", "docs", "tests", "README.md", "AGENTS.md"):
        base = ROOT / folder
        for path in [base] if base.is_file() else base.rglob("*"):
            if (
                path.is_file()
                and path.suffix in {".py", ".json", ".md", ".ini", ".toml"}
                and "__pycache__" not in path.parts
            ):
                yield path


def test_no_file_holds_something_that_looks_like_a_real_key_or_token():
    for path in text_files():
        assert not KEY_PATTERN.search(path.read_text(encoding="utf-8")), path.relative_to(ROOT)


def test_the_only_password_in_a_connection_string_is_the_invented_one_on_an_example_host():
    for path in text_files():
        if path.name == "test_steps.py":
            continue
        for password, host in CONNECTION_WITH_PASSWORD.findall(path.read_text(encoding="utf-8")):
            if password != "password" and not password.startswith(("<", "${")):
                assert password == INVENTED_PASSWORD and host.endswith(".example"), path.relative_to(ROOT)


def test_the_password_check_reads_only_the_part_of_a_url_before_its_query_and_fragment():
    assert CONNECTION_WITH_PASSWORD.findall("https://login.acme-law.example?next=intake:start@home") == []
    assert CONNECTION_WITH_PASSWORD.findall("https://docs.acme-law.example#user:pass@section") == []
    found = CONNECTION_WITH_PASSWORD.findall(f"postgresql://intake:{INVENTED_PASSWORD}@db.acme-law.example?ssl=1")
    assert found == [(INVENTED_PASSWORD, "db.acme-law.example")]


def test_the_password_check_reads_a_compose_reference_in_the_user_name_whole():
    for user in ("${DB_USER:?set it}", "$DB_USER", "intake$${x"):
        found = CONNECTION_WITH_PASSWORD.findall(f"postgresql://{user}:hunter2@db.acme-law.example/intake")
        assert found == [("hunter2", "db.acme-law.example")], user


def test_the_key_check_finds_keys_and_tokens():
    for text in ("sk-ant-" + "a" * 30, "ghp_" + "b" * 36, "eyJ" + "c" * 20 + ".eyJ" + "d" * 20 + "." + "e" * 20):
        assert KEY_PATTERN.search(text)
    assert not KEY_PATTERN.search("sk-ant-test-0000")


@pytest.mark.parametrize("step", HANDS_ON)
def test_every_given_json_file_says_it_is_invented(step):
    for path in (EXERCISES / step / "problem").glob("*.json"):
        about = json.loads(path.read_text(encoding="utf-8")).get("_about", "")
        assert about.startswith("Invented"), f"{step}: {path.name} has no _about note that says it is invented"


def test_no_text_names_a_course_or_module_planned_or_coming_soon():
    # The wording rule in AGENTS.md: never "planned" or "coming soon"; link the course, module or step instead.
    # AGENTS.md itself states the rule, so it is the one file that may hold the words.
    for path in text_files():
        if path.name in {"AGENTS.md", "test_steps.py"}:
            continue
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\b(planned|coming soon)\b", text, re.IGNORECASE), path.relative_to(ROOT)


def test_the_offline_guard_refuses_a_connection_to_another_computer():
    import socket

    with socket.socket() as connection, pytest.raises(RuntimeError, match="must run offline"):
        connection.connect(("192.0.2.1", 443))  # TEST-NET-1: an address kept for examples
    with socket.socket() as connection, pytest.raises(RuntimeError, match="must run offline"):
        connection.connect_ex(("192.0.2.1", 443))
    with pytest.raises(RuntimeError, match="must run offline"):
        socket.getaddrinfo("pydantic.dev", 443)


def test_step_1_1s_review_is_step_0_1s_solution_unchanged():
    # Step 1.1 checks its Dockerfile with step 0.1's review, given as review.py. The two must not drift apart.
    review = functions(EXERCISES / "10" / "solution" / "review.py")
    solution = functions(EXERCISES / "01" / "solution" / "main.py")
    assert set(review) == set(solution)
    for name, node in review.items():
        assert ast.dump(node) == ast.dump(solution[name]), name


def test_step_3_4s_scan_is_step_0_2s_solution_unchanged():
    # Step 3.4 runs step 0.2's scan over every commit of a pull request, given as scan.py. The two must not drift apart.
    for side in ("problem", "solution"):
        scan = functions(EXERCISES / "36" / side / "scan.py")
        solution = functions(EXERCISES / "02" / "solution" / "main.py")
        assert set(scan) == set(solution)
        for name, node in scan.items():
            assert ast.dump(node) == ast.dump(solution[name]), (side, name)
