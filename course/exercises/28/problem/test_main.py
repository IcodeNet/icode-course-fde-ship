"""Tests for step 2.5. Pipelines and recorded gate reports read as data: no GitHub, no model and no network."""

from main import deploy_refusal, gate_problems, load, simulate

COMMIT = "4d5e6f7a8b9c" + "0" * 28


GATE_STEP = {"run": "python gate_exit.py report.json"}


def job(needs=None, **settings):
    # Every job's one step runs the gate's exit, so eval-gate made with job() runs the gate; other jobs ignore it.
    found = {"runs-on": "ubuntu-24.04", "steps": [GATE_STEP], **settings}
    if needs is not None:
        found["needs"] = needs
    return found


def pipeline(**jobs):
    return {"on": "push", "jobs": {"test": job(), "eval-gate": job("test"), **jobs}}


def report(result="pass", commit=COMMIT, reasons=("within every bar",)):
    return {"result": result, "reasons": list(reasons), "set_version": "intake-golden-2027.01", "commit": commit}


# gate_problems: nothing deploys past a failed gate.


def test_the_firms_pipeline_has_no_problems():
    assert gate_problems(load("pipeline.yml")) == []


def test_the_pilots_gate_runs_and_nothing_waits_for_it():
    assert gate_problems(load("pipeline-pilot.yml")) == [
        "eval-gate has continue-on-error, so a failed gate does not fail the run.",
        "deploy-staging does not wait for eval-gate.",
        "deploy-production runs with !cancelled() in its if, so it can run when eval-gate fails.",
    ]


def test_a_pipeline_with_no_gate_says_only_that():
    assert gate_problems({"jobs": {"deploy": job(environment="production")}}) == ["The workflow has no eval-gate job."]
    assert gate_problems({}) == ["The workflow has no eval-gate job."]


def test_continue_on_error_false_on_the_gate_is_fine():
    workflow = pipeline(**{"eval-gate": job("test", **{"continue-on-error": False})})
    assert gate_problems(workflow) == []
    steps = [{"run": "python -m pytest evals -q", "continue-on-error": False}, {"run": "python gate_exit.py r.json"}]
    assert gate_problems(pipeline(**{"eval-gate": job("test", steps=steps)})) == []


def test_a_gate_job_that_never_lets_the_gate_decide_is_refused():
    missing = (
        "eval-gate has no step that runs gate_exit.py on its own, with no if:, so the job can pass without the gate "
        "deciding."
    )
    for steps in (
        [{"run": "python gate_exit.py report.json || true"}],
        [{"run": "python gate_exit.py report.json; exit 0"}],
        [{"run": "python gate_exit.py report.json", "if": "${{ false }}"}],
        [{"run": "echo ok"}],
        [{"run": "echo gate_exit.py"}],
        [{"run": "python gate_exit.py report.json &"}],
        [{"run": "python gate_exit.py report.json | tee gate.log"}],
        [{"run": "! python gate_exit.py report.json"}],
        [{"run": "true>/tmp/gate_exit.py"}],
        [{"run": "python gate_exit.py report.json\nexit 0"}],
        [{"run": "python gate_exit.py\nexit 0"}],
        [],
    ):
        assert gate_problems(pipeline(**{"eval-gate": job("test", steps=steps)})) == [missing], steps
    two_lines = [{"run": "python -m pytest evals -q\n"}, {"run": "  python gate_exit.py report.json\n"}]
    assert gate_problems(pipeline(**{"eval-gate": job("test", steps=two_lines)})) == []


def test_a_real_gate_run_may_name_its_path_and_redirect_its_output():
    for run in (
        'python gate_exit.py "report>review.json"',
        "python gate_exit.py report.json > gate.log",
        "python3 gate_exit.py report.json 2>/dev/null",
        "python gate_exit.py < report.json",
        "$GITHUB_WORKSPACE/gate_exit.py report.json",
        "~/gate_exit.py report.json",
        "./scripts/gate_exit.py report.json",
        "python gate_exit.py report.json > gate.log 2>&1",
        "python gate_exit.py report.json &> gate.log",
        "./tools!v2/gate_exit.py report.json",
    ):
        assert gate_problems(pipeline(**{"eval-gate": job("test", steps=[{"run": run}])})) == [], run


def test_continue_on_error_as_an_expression_on_the_gate_is_refused():
    # GitHub works an expression out when the run starts, so the file cannot show it is false.
    for value in ("${{ true }}", "${{ github.ref == 'refs/heads/main' }}", "true"):
        workflow = pipeline(**{"eval-gate": job("test", **{"continue-on-error": value})})
        assert gate_problems(workflow) == ["eval-gate has continue-on-error, so a failed gate does not fail the run."]


def test_continue_on_error_on_a_step_of_the_gate_is_refused():
    steps = [
        {"run": "python -m pytest evals -q"},
        {"run": "python gate_exit.py report.json", "continue-on-error": True},
        {"run": "echo done", "continue-on-error": "${{ true }}"},
    ]
    workflow = pipeline(**{"eval-gate": job("test", steps=steps)})
    assert gate_problems(workflow) == [
        "eval-gate: step 2 has continue-on-error, so a blocked gate still lets the job succeed.",
        "eval-gate: step 3 has continue-on-error, so a blocked gate still lets the job succeed.",
    ]
    # Only the gate's steps are read: a step of another job may go on after an error.
    other = pipeline(report=job("test", steps=[{"run": "x", "continue-on-error": True}]))
    assert gate_problems(other) == []


def test_every_deploy_job_must_wait_for_the_gate_directly_or_not():
    workflow = pipeline(
        stage=job("eval-gate", environment="staging"),
        live=job("stage", environment={"name": "production"}),
        preview=job("test", environment="preview"),
        report=job("test"),
    )
    assert gate_problems(workflow) == ["preview does not wait for eval-gate."]


def test_a_status_check_in_a_deploy_jobs_if_is_named_as_written():
    for condition, named in (
        ("always()", "always()"),
        ("${{ always() }}", "always()"),
        ("${{ !cancelled() }}", "!cancelled()"),
        ("${{ ! cancelled() }}", "!cancelled()"),
        ("failure() || github.ref == 'refs/heads/main'", "failure()"),
        ("${{ always( ) && github.ref == 'refs/heads/main' }}", "always()"),
        ("cancelled()", "cancelled()"),
        ("${{ !success() }}", "!success()"),
        ("! success ( )", "!success()"),
        ("${{ !(success()) }}", "!success()"),
        ("${{ success() == false }}", "!success()"),
        ("${{ !failure() }}", "!failure()"),
    ):
        workflow = pipeline(live=job("eval-gate", environment="production", **{"if": condition}))
        assert gate_problems(workflow) == [f"live runs with {named} in its if, so it can run when eval-gate fails."], (
            condition
        )


def test_other_conditions_on_a_deploy_job_are_fine():
    for condition in ("github.ref == 'refs/heads/main'", "${{ success() }}", "${{ inputs.alwaysDeploy }}"):
        workflow = pipeline(live=job("eval-gate", environment="production", **{"if": condition}))
        assert gate_problems(workflow) == [], condition


def test_a_job_that_deploys_nothing_may_run_always():
    workflow = pipeline(live=job("eval-gate", environment="production"), notify=job("live", **{"if": "always()"}))
    assert gate_problems(workflow) == []


# simulate: GitHub's rules for jobs that need others.


def test_a_failed_gate_skips_every_deploy_in_the_firms_pipeline():
    ended = simulate(load("pipeline.yml"), {"eval-gate"})
    assert ended == {
        "test": "success",
        "build": "success",
        "scan": "success",
        "eval-gate": "failure",
        "deploy-staging": "skipped",
        "deploy-production": "skipped",
        "notify": "success",
    }


def test_in_the_pilots_pipeline_both_deploys_run_after_a_failed_gate():
    ended = simulate(load("pipeline-pilot.yml"), {"eval-gate"})
    assert ended["eval-gate"] == "failure"
    assert ended["deploy-staging"] == "success" and ended["deploy-production"] == "success"


def test_when_nothing_fails_everything_runs():
    assert set(simulate(load("pipeline.yml"), set()).values()) == {"success"}


def test_a_failure_or_a_skip_reaches_every_job_after_it():
    workflow = pipeline(a=job("eval-gate"), b=job("a"), c=job("b"))
    ended = simulate(workflow, {"test"})
    assert ended == {"test": "failure", "eval-gate": "skipped", "a": "skipped", "b": "skipped", "c": "skipped"}


def test_an_earlier_failure_skips_a_job_even_after_one_that_ran_always():
    workflow = pipeline(middle=job("eval-gate", **{"if": "always()"}), live=job("middle", environment="production"))
    ended = simulate(workflow, {"eval-gate"})
    assert ended["middle"] == "success" and ended["live"] == "skipped"


def test_always_and_not_cancelled_run_whatever_happened():
    for condition in ("always()", "${{ !cancelled() }}", "always( )", "${{ ! cancelled() }}"):
        workflow = pipeline(live=job("eval-gate", **{"if": condition}))
        assert simulate(workflow, {"test"})["live"] == "success", condition
        assert simulate(workflow, {"test", "live"})["live"] == "failure", condition


def test_not_success_runs_only_when_something_upstream_did_not_succeed():
    for condition in ("${{ !success() }}", "! success( )"):
        workflow = pipeline(live=job("eval-gate", environment="production", **{"if": condition}))
        assert simulate(workflow, set())["live"] == "skipped", condition
        assert simulate(workflow, {"eval-gate"})["live"] == "success", condition


def test_not_success_also_runs_after_a_job_upstream_was_skipped():
    workflow = pipeline(side=job("not-a-job"), live=job("side", **{"if": "${{ !success() }}"}))
    ended = simulate(workflow, set())
    assert ended["side"] == "skipped" and ended["live"] == "success"


def test_other_spellings_of_not_success_are_simulated_the_same():
    for condition in ("${{ !(success()) }}", "${{ success() == false }}", "success() != true"):
        workflow = pipeline(live=job("eval-gate", environment="production", **{"if": condition}))
        assert simulate(workflow, set())["live"] == "skipped", condition
        assert simulate(workflow, {"eval-gate"})["live"] == "success", condition


def test_not_failure_runs_unless_something_upstream_failed():
    workflow = pipeline(live=job("eval-gate", **{"if": "${{ !failure() }}"}))
    assert simulate(workflow, set())["live"] == "success"
    assert simulate(workflow, {"eval-gate"})["live"] == "skipped"
    skipped = pipeline(side=job("not-a-job"), live=job("side", **{"if": "!failure()"}))
    assert simulate(skipped, set())["live"] == "success"


def test_failure_runs_only_after_a_failure_upstream():
    workflow = pipeline(alert=job("eval-gate", **{"if": "${{ failure() }}"}))
    assert simulate(workflow, set())["alert"] == "skipped"
    assert simulate(workflow, {"eval-gate"})["alert"] == "success"
    assert simulate(workflow, {"test"})["alert"] == "success"


def test_failure_does_not_count_a_skip_as_a_failure():
    workflow = pipeline(side=job("not-a-job"), alert=job("side", **{"if": "failure()"}))
    ended = simulate(workflow, set())
    assert ended["side"] == "skipped" and ended["alert"] == "skipped"


def test_cancelled_alone_never_runs_here():
    workflow = pipeline(cleanup=job("eval-gate", **{"if": "cancelled()"}))
    assert simulate(workflow, {"eval-gate"})["cleanup"] == "skipped"
    assert simulate(workflow, set())["cleanup"] == "skipped"


def test_any_other_condition_is_read_as_success():
    workflow = pipeline(live=job("eval-gate", **{"if": "github.ref == 'refs/heads/main'"}))
    assert simulate(workflow, set())["live"] == "success"
    assert simulate(workflow, {"eval-gate"})["live"] == "skipped"


def test_jobs_come_back_in_the_files_order_whatever_they_need():
    workflow = {"jobs": {"deploy": job("build"), "build": job("test"), "test": job()}}
    ended = simulate(workflow, set())
    assert list(ended) == ["deploy", "build", "test"] and set(ended.values()) == {"success"}


def test_a_job_that_needs_a_missing_job_is_skipped():
    ended = simulate({"jobs": {"build": job("tset"), "scan": job("build")}}, set())
    assert ended == {"build": "skipped", "scan": "skipped"}


def test_a_loop_of_needs_ends():
    ended = simulate({"jobs": {"a": job("b"), "b": job("a")}}, set())
    assert ended == {"a": "skipped", "b": "skipped"}


# deploy_refusal: only a pass, for this commit, deploys.


def test_a_pass_for_this_commit_deploys():
    assert deploy_refusal(load("report-pass.json"), COMMIT) is None
    assert deploy_refusal(report(), COMMIT) is None


def test_a_block_names_its_reasons():
    recorded = load("report-block.json")
    assert deploy_refusal(recorded, recorded["commit"]) == (
        "The eval gate says block: key dates: 91.2% against a bar of 97%, 9 cases worse than the baseline; "
        "conflict names: 1 party name changed."
    )


def test_inconclusive_or_an_unknown_result_never_deploys():
    assert deploy_refusal(report("inconclusive", reasons=["too few cases"]), COMMIT) == (
        "The eval gate says inconclusive: too few cases."
    )
    assert deploy_refusal(report("PASS"), COMMIT) == "The eval gate says PASS: within every bar."
    assert deploy_refusal({"commit": COMMIT}, COMMIT) == "The eval gate says None: ."


def test_a_report_for_another_commit_is_refused_even_when_it_passed():
    other = "5e6f7a8b9c0d" + "0" * 28
    assert deploy_refusal(report(commit=other), COMMIT) == (
        f"The eval report is for commit {other}, not {COMMIT}; run the gate on this commit."
    )
    assert deploy_refusal(report("block", commit=other), COMMIT).startswith("The eval report is for commit")


def test_no_report_means_the_eval_did_not_run():
    assert deploy_refusal(None, COMMIT) == "There is no eval report, so the eval did not run; nothing deploys."
