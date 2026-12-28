"""Step 2.5: the eval gate as a job. Course 5's regression gate runs before the deploy jobs, and a deploy cannot start
when the gate fails.

Everything here reads files beside this one: the pipeline and two recorded gate reports. No GitHub, no model and no
network. Run it with `python main.py`.
"""

import json
import re
from pathlib import Path
from typing import Any, Literal

import yaml  # type: ignore[import-untyped]

HERE = Path(__file__).parent

# The job that runs course 5's gate. The firm names it eval-gate in every pipeline.
GATE = "eval-gate"
# GitHub's status check functions other than success(). An `if:` that holds one replaces the default success(), so
# its job can run after a job it needs has failed.
STATUS_CHECK = re.compile(
    r"!?(?:always|failure|cancelled)\(\)|!success\(\)"
    r"|(?:always|failure|cancelled|success)\(\)(?:==|!=)|(?:==|!=)!?(?:always|failure|cancelled|success)\(\)"
)


def normalise(condition: str) -> str:
    """An `if:` written one way, so one expression gets one answer: spaces taken out, then `!(f())` read as `!f()`,
    `f()==false` and `f()!=true` as `!f()`, and `f()==true` and `f()!=false` as `f()`, for each status function f
    (success, failure, always, cancelled). STATUS_CHECK and the simulator both read what this gives."""
    text = re.sub(r"\s+", "", condition)
    functions = r"(success|failure|always|cancelled)\(\)"
    text = re.sub(rf"!\({functions}\)", r"!\1()", text)
    text = re.sub(rf"{functions}(?:==false|!=true)|(?:false==|true!=){functions}", lambda m: f"!{m[1] or m[2]}()", text)
    return re.sub(rf"{functions}(?:==true|!=false)|(?:true==|false!=){functions}", lambda m: f"{m[1] or m[2]}()", text)


# The command in eval-gate that turns the gate's result into the job's exit code (course 5's gate_exit), and what joins
# two shell commands in one `run` (&&, ||, ;, a pipe or a new line): `gate_exit.py report.json || true` never fails.
GATE_COMMAND = "gate_exit.py"
# A step that really runs the gate: gate_exit.py, by a path or through python or python3, in the foreground, as the
# whole command, with only its arguments after it, on one line. Redirects of its input or output (`> gate.log`,
# `2>/dev/null`, `> gate.log 2>&1`, `&> gate.log`) are fine: they do not change its exit code. `echo gate_exit.py`,
# `… || true`, `…; exit 0`, a pipe, a trailing `&` (which runs it in the background, so the step ends before the gate
# decides), `!` before it, a second line, and a path that is itself a redirect, such as `true>/tmp/gate_exit.py`,
# which writes a file and runs nothing, do not match.
GATE_RUN = re.compile(
    r"(?:python3?[ \t]+)?(?:[^\s<>&|;!][^\s<>&|;]*/)?gate_exit\.py(?:[ \t]+(?:\d*[<>]&[\d-]|&>|[^\n&|;!])*)?"
)

Result = Literal["success", "failure", "skipped"]


def load(name: str) -> Any:
    """A file beside this one: JSON, or YAML for a workflow, with `on:` put back under "on" (step 2.1)."""
    text = (HERE / name).read_text(encoding="utf-8")
    if not name.endswith((".yml", ".yaml")):
        return json.loads(text)
    workflow: dict[Any, Any] = yaml.safe_load(text)
    if True in workflow:
        workflow["on"] = workflow.pop(True)
    return workflow


def needs(job: dict[str, Any]) -> list[str]:
    """The jobs a job waits for directly."""
    value = job.get("needs") or []
    return [value] if isinstance(value, str) else [str(item) for item in value]


def upstream(workflow: dict[str, Any], job: str) -> set[str]:
    """Every job that `job` waits for, directly or through others (step 2.1's solution)."""
    jobs: dict[str, Any] = workflow.get("jobs") or {}
    found: set[str] = set()
    waiting = list(needs(jobs.get(job) or {}))
    while waiting:
        name = waiting.pop()
        if name in found or name == job:
            continue
        found.add(name)
        waiting.extend(needs(jobs.get(name) or {}))
    return found


def deploy_jobs(workflow: dict[str, Any]) -> list[str]:
    """The jobs that deploy: every job with an `environment`, in the file's order."""
    return [name for name, job in (workflow.get("jobs") or {}).items() if job.get("environment") is not None]


def gate_problems(workflow: dict[str, Any]) -> list[str]:
    """What lets a deploy go ahead when the gate fails. Empty means none.

    In this order:
    1. No GATE job: "The workflow has no eval-gate job." and nothing else is checked.
    2. `continue-on-error` on GATE, at either level, with any value but false (true, or an expression such as
       ${{ true }}, which GitHub works out only when the run starts): when absent or false it is fine.
       - on the job: "eval-gate has continue-on-error, so a failed gate does not fail the run."
       - on a step of the job, step by step, counted from 1: "eval-gate: step <n> has continue-on-error, so a blocked
         gate still lets the job succeed."
    3. No step of GATE, with no `if:`, whose `run` (without surrounding spaces) is all GATE_RUN: "eval-gate has no
       step that runs gate_exit.py on its own, with no if:, so the job can pass without the gate deciding."
    4. For each deploy job (deploy_jobs), each that applies:
       - GATE is not upstream of it: "<job> does not wait for eval-gate."
       - its `if:`, normalised, holds a status check other than a plain success() (STATUS_CHECK: always(),
         failure(), cancelled(), any of them negated, !success(), or a status function compared with == or !=; the
         first one found is named as STATUS_CHECK matched it, such as always(), !cancelled() or !success()): "<job>
         runs with <check> in its if, so it can run when eval-gate fails."
    """
    jobs: dict[str, Any] = workflow.get("jobs") or {}
    if GATE not in jobs:
        return [f"The workflow has no {GATE} job."]
    problems: list[str] = []
    if jobs[GATE].get("continue-on-error", False) is not False:
        problems.append(f"{GATE} has continue-on-error, so a failed gate does not fail the run.")
    for number, step in enumerate(jobs[GATE].get("steps") or [], start=1):
        if step.get("continue-on-error", False) is not False:
            problems.append(
                f"{GATE}: step {number} has continue-on-error, so a blocked gate still lets the job succeed."
            )
    gate_steps = [
        step
        for step in jobs[GATE].get("steps") or []
        if "if" not in step and GATE_RUN.fullmatch(str(step.get("run", "")).strip())
    ]
    if not gate_steps:
        problems.append(
            f"{GATE} has no step that runs {GATE_COMMAND} on its own, with no if:, so the job can pass without the "
            "gate deciding."
        )
    for name in deploy_jobs(workflow):
        if GATE not in upstream(workflow, name):
            problems.append(f"{name} does not wait for {GATE}.")
        found = STATUS_CHECK.search(normalise(str(jobs[name].get("if", ""))))
        if found:
            check = found.group(0)
            problems.append(f"{name} runs with {check} in its if, so it can run when {GATE} fails.")
    return problems


def simulate(workflow: dict[str, Any], failing: set[str]) -> dict[str, Result]:
    """How each job of a run ends when the jobs in `failing` fail if they run: GitHub's rules for jobs that need
    others, for the `if:` forms this course uses. Jobs in the file's order; a job is decided after every job it needs.

    A job runs, or is skipped, by its `if:`, normalised (so `! cancelled()` is `!cancelled()`, and
    `success() == false` is `!success()`):
    - holding always() or !cancelled(): it runs whatever happened before it;
    - holding !success(): it runs only when a job upstream of it did not succeed (failed or was skipped);
    - holding !failure(): it runs only when no job upstream of it failed;
    - holding failure(): it runs only when a job upstream of it failed;
    - holding cancelled() alone: it is skipped (this model has no cancelled runs);
    - anything else, or no `if:`, means success(): it runs only when every job upstream of it succeeded. The rest of
      such an expression is not evaluated: this model reads it as true.
    A job that runs ends "failure" when it is in `failing` and "success" otherwise; one that does not run, "skipped".
    A job that needs a job the workflow does not have is skipped. `continue-on-error` is not modelled: gate_problems
    refuses it on the gate.
    """
    jobs: dict[str, Any] = workflow.get("jobs") or {}
    ended: dict[str, Result] = {}

    def decide(name: str, seen: frozenset[str]) -> Result:
        if name in ended:
            return ended[name]
        if name not in jobs or name in seen:
            return "skipped"
        for need in needs(jobs[name]):
            decide(need, seen | {name})
        before = [ended.get(job, "skipped") for job in upstream(workflow, name)]
        condition = normalise(str(jobs[name].get("if", "")))
        if "always()" in condition or "!cancelled()" in condition:
            runs = True
        elif "!success()" in condition:
            runs = any(result != "success" for result in before)
        elif "!failure()" in condition:
            runs = "failure" not in before
        elif "failure()" in condition:
            runs = "failure" in before
        elif "cancelled()" in condition:
            runs = False
        else:
            # A job the workflow does not have never ends "success", so a job that needs one is skipped.
            runs = all(result == "success" for result in before)
        ended[name] = ("failure" if name in failing else "success") if runs else "skipped"
        return ended[name]

    for name in jobs:
        decide(name, frozenset())
    return {name: ended[name] for name in jobs}


def deploy_refusal(report: dict[str, Any] | None, commit: str) -> str | None:
    """Why the pipeline may not deploy `commit` on this gate report, or None when it may.

    `report` is course 5's report.json: "result" (pass, block or inconclusive), "reasons", "set_version" and the
    "commit" the gate judged; None when the gate wrote no report. In this order:
    - no report: "There is no eval report, so the eval did not run; nothing deploys."
    - a report for another commit: "The eval report is for commit <its commit>, not <commit>; run the gate on this
      commit."
    - any result but "pass": "The eval gate says <result>: <reasons, joined with "; ">." An inconclusive result
      that a gate-policy owner accepted lets a pull request merge in course 5; it never deploys to production.
    """
    if report is None:
        return "There is no eval report, so the eval did not run; nothing deploys."
    if report.get("commit") != commit:
        return f"The eval report is for commit {report.get('commit')}, not {commit}; run the gate on this commit."
    if report.get("result") != "pass":
        return f"The eval gate says {report.get('result')}: {'; '.join(report.get('reasons') or [])}."
    return None


if __name__ == "__main__":
    for file in ("pipeline-pilot.yml", "pipeline.yml"):
        workflow = load(file)
        print(f"{file}:")
        for line in gate_problems(workflow) or ["No problems found."]:
            print(" ", line)
        ended = simulate(workflow, {GATE})
        print("  When eval-gate fails:", ", ".join(f"{name} {result}" for name, result in ended.items()))
    for file in ("report-pass.json", "report-block.json"):
        report = load(file)
        print(f"{file}:", deploy_refusal(report, report["commit"]) or "deploy")
