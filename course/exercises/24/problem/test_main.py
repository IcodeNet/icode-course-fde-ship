"""Tests for step 2.3. A recorded GitHub answer, workflows and a deploy record read as data: no GitHub, no cloud and
no network."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from main import Deploy, deploy_record, environment_problems, load, promotion_problems, promotion_refusal

DIGEST = "${{ needs.build.outputs.digest }}"
A, B, C = ("sha256:" + pair * 32 for pair in ("a1", "b2", "c3"))
COMMIT = "1a2b3c4d5e6f" + "0" * 28
NO_REVIEWERS = "production has no required reviewers, so anyone who can run the workflow can deploy to it."
SELF_REVIEW = "production lets whoever started a deployment approve it; turn on prevent self-review."
ANY_BRANCH = "production can be deployed from any branch; allow protected branches only."
REVIEWER = {"type": "User", "reviewer": {"login": "it-manager", "id": 5150010}}


def environment(name, rules=(), branches=None):
    return {"name": name, "protection_rules": list(rules), "deployment_branch_policy": branches}


def reviewers(*people, prevent=True):
    return {"type": "required_reviewers", "prevent_self_review": prevent, "reviewers": list(people)}


PROTECTED = {"protected_branches": True, "custom_branch_policies": False}


def answer(*environments):
    return {"total_count": len(environments), "environments": list(environments)}


def deploy(environment="staging", digest=A, status="succeeded", at="2027-01-11T10:02:00Z", commit=COMMIT):
    return Deploy(environment=environment, commit=commit, digest=digest, run_id=1, at=at, status=status)


def job(*steps, environment=None, needs=None):
    found = {"runs-on": "ubuntu-24.04", "steps": list(steps)}
    if environment is not None:
        found["environment"] = environment
    if needs is not None:
        found["needs"] = needs
    return found


def pipeline(**jobs):
    return {"on": "push", "permissions": {"contents": "read"}, "jobs": {"build": job({"run": "make"}), **jobs}}


# environment_problems: production needs a person who approves.


def test_the_firms_environments_have_no_problems():
    assert environment_problems(load("environments.json")) == []


def test_the_pilot_had_no_staging_and_an_open_production():
    assert environment_problems(load("environments-pilot.json")) == [
        "There is no staging environment.",
        NO_REVIEWERS,
        ANY_BRANCH,
    ]


def test_missing_environments_are_named():
    assert environment_problems(answer()) == ["There is no staging environment.", "There is no production environment."]
    assert environment_problems({}) == ["There is no staging environment.", "There is no production environment."]
    staging_only = answer(environment("staging"))
    assert environment_problems(staging_only) == ["There is no production environment."]


def test_a_reviewer_rule_with_nobody_in_it_is_no_reviewer():
    production = environment("production", [reviewers()], PROTECTED)
    assert environment_problems(answer(environment("staging"), production)) == [NO_REVIEWERS]


def test_self_review_must_be_prevented():
    production = environment("production", [reviewers(REVIEWER, prevent=False)], PROTECTED)
    assert environment_problems(answer(environment("staging"), production)) == [SELF_REVIEW]
    unsaid = environment("production", [{"type": "required_reviewers", "reviewers": [REVIEWER]}], PROTECTED)
    assert environment_problems(answer(environment("staging"), unsaid)) == [SELF_REVIEW]


def test_other_rules_are_not_reviewers():
    rules = [{"type": "wait_timer", "wait_timer": 30}, {"type": "branch_policy"}]
    production = environment("production", rules, PROTECTED)
    assert environment_problems(answer(environment("staging"), production)) == [NO_REVIEWERS]


def test_production_deploys_only_from_protected_or_chosen_branches():
    for branches in (None, {"protected_branches": False, "custom_branch_policies": False}):
        production = environment("production", [reviewers(REVIEWER)], branches)
        assert environment_problems(answer(environment("staging"), production)) == [ANY_BRANCH], branches
    for branches in (PROTECTED, {"protected_branches": False, "custom_branch_policies": True}):
        production = environment("production", [reviewers(REVIEWER)], branches)
        assert environment_problems(answer(environment("staging"), production)) == [], branches


def test_every_problem_of_production_in_order():
    production = environment("production", [reviewers(prevent=False)])
    assert environment_problems(answer(production)) == [
        "There is no staging environment.",
        NO_REVIEWERS,
        SELF_REVIEW,
        ANY_BRANCH,
    ]


# promotion_problems: the tested digest goes to production, never a new build.


def test_the_firms_workflow_promotes_one_digest():
    assert promotion_problems(load("deploy.yml")) == []


def test_the_pilots_production_builds_again_and_skips_staging():
    assert promotion_problems(load("deploy-pilot.yml")) == [
        "deploy-production builds an image; deploy the digest the build job pushed.",
        "deploy-production does not deploy needs.build.outputs.digest.",
        "deploy-production deploys acme-law/intake:latest, a tag that can be pushed again; deploy the digest.",
        "deploy-production does not wait for build.",
        "deploy-production does not wait for deploy-staging, so production can run an image staging never ran.",
    ]


def test_a_workflow_with_no_deploy_jobs_says_so():
    assert promotion_problems(pipeline()) == ["No job deploys to staging.", "No job deploys to production."]
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
    assert promotion_problems(pipeline(stage=staging)) == ["No job deploys to production."]


def test_an_environment_may_be_a_name_or_a_mapping():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment={"name": "staging"}, needs="build")
    production = job({"run": f"./deploy.sh {DIGEST}"}, environment="production", needs=["build", "stage"])
    assert promotion_problems(pipeline(stage=staging, live=production)) == []


def test_any_build_in_a_deploy_job_is_named():
    builds = [
        {"run": "docker build -t x ."},
        {"run": "docker buildx build --push ."},
        {"run": "docker image build ."},
        {"uses": "docker/build-push-action@c3c9e263c25d99ce0380d002d59b67737d91b0dc", "with": {"push": True}},
        {"uses": "Docker/Build-Push-Action@c3c9e263c25d99ce0380d002d59b67737d91b0dc"},
    ]
    for step in builds:
        staging = job(step, {"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
        production = job({"run": f"./deploy.sh {DIGEST}"}, environment="production", needs=["build", "stage"])
        assert promotion_problems(pipeline(stage=staging, live=production)) == [
            "stage builds an image; deploy the digest the build job pushed."
        ], step


def test_the_digest_may_be_named_in_a_run_an_input_or_an_env_with_or_without_spaces():
    for step in (
        {"run": "./deploy.sh ${{needs.build.outputs.digest}}"},
        # Through env, as step 2.4 teaches for any value that reaches a shell.
        {"env": {"DIGEST": DIGEST}, "run": './deploy.sh "$DIGEST"'},
        {"uses": "acme-law/deploy@" + "0" * 40, "with": {"image": f"registry.example/intake@{DIGEST}"}},
        {"run": "./deploy.sh ${{   needs.build.outputs.digest   }}"},
    ):
        staging = job(step, environment="staging", needs="build")
        production = job(step, environment="production", needs=["build", "stage"])
        assert promotion_problems(pipeline(stage=staging, live=production)) == [], step


def test_a_tag_or_another_output_is_not_the_built_digest():
    for step in (
        {"run": "./deploy.sh ${{ needs.build.outputs.tag }}"},
        {"run": "./deploy.sh ${{ needs.scan.outputs.digest }}"},
        {"env": {"DIGEST": "${{ needs.build.outputs.tag }}"}, "run": './deploy.sh "$DIGEST"'},
    ):
        staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
        production = job(step, environment="production", needs=["build", "stage"])
        assert promotion_problems(pipeline(stage=staging, live=production)) == [
            "live does not deploy needs.build.outputs.digest."
        ], step


def test_waiting_for_staging_may_be_through_other_jobs_but_build_is_needed_directly():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs=["build", "scan"])
    smoke = job({"run": "./smoke.sh"}, needs="stage")
    production = job({"run": f"./deploy.sh {DIGEST}"}, environment="production", needs=["build", "smoke"])
    found = pipeline(scan=job({"run": "x"}, needs="build"), stage=staging, smoke=smoke, live=production)
    assert promotion_problems(found) == []


def test_reading_builds_digest_through_another_job_gives_an_empty_value():
    # GitHub's needs context holds only the jobs a job needs directly, so needs.build is empty here.
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="scan")
    production = job(
        {"env": {"DIGEST": DIGEST}, "run": './deploy.sh "$DIGEST"'}, environment="production", needs="stage"
    )
    found = pipeline(scan=job({"run": "x"}, needs="build"), stage=staging, live=production)
    assert promotion_problems(found) == [
        "stage reads needs.build.outputs.digest but does not need build directly, so the value is empty.",
        "live reads needs.build.outputs.digest but does not need build directly, so the value is empty.",
    ]


def test_the_deploy_step_itself_must_take_the_digest_and_name_no_tag():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")

    def found(*steps):
        live = job(*steps, environment="production", needs=["build", "stage"])
        return promotion_problems(pipeline(stage=staging, live=live))

    missing = "live does not deploy needs.build.outputs.digest."
    sha_tag = "live deploys acme-law/intake:${{ github.sha }}, a tag that can be pushed again; deploy the digest."
    plain_tag = "live deploys intake:latest, a tag that can be pushed again; deploy the digest."
    # An echo of the digest, then a deploy of a tag written as an expression.
    assert found(
        {"run": f"echo {DIGEST}"}, {"run": "./scripts/deploy.sh production acme-law/intake:${{ github.sha }}"}
    ) == [
        missing,
        sha_tag,
    ]
    # A tag with no "/" in it, and a tag passed through env.
    assert found({"run": f"echo {DIGEST}"}, {"run": "./scripts/deploy.sh production intake:latest"}) == [
        missing,
        plain_tag,
    ]
    through_env = {
        "env": {"DIGEST": DIGEST, "IMAGE": "intake:latest"},
        "run": 'echo "$DIGEST" && ./scripts/deploy.sh "$IMAGE"',
    }
    assert found(through_env) == [missing, plain_tag]
    # The digest read on one line and an image from elsewhere deployed on the next: only the deploying line counts.
    for run in (
        'echo "$DIGEST"\n./scripts/deploy.sh production "$IMAGE"',
        'echo "$DIGEST" && ./scripts/deploy.sh "$IMAGE"',
    ):
        other = {"env": {"DIGEST": DIGEST, "IMAGE": "${{ inputs.image }}"}, "run": run}
        assert found(other) == [missing], run
    deploying_line = {"env": {"DIGEST": DIGEST}, "run": 'echo starting\n./scripts/deploy.sh production "$DIGEST"'}
    assert found(deploying_line) == []
    # A deploy that names no image, after a step that only echoes the digest.
    assert found({"env": {"DIGEST": DIGEST}, "run": 'echo "$DIGEST"'}, {"run": "./scripts/deploy.sh production"}) == [
        missing
    ]
    # No step that deploys at all.
    assert found({"run": f"echo {DIGEST}"}) == [missing]
    # A tag pinned by the digest after it is fine, and so is a deploy action's input.
    assert found({"run": f"./scripts/deploy.sh production intake:release@{DIGEST}"}) == []
    ported = "localhost:5000/team/intake:1.4@sha256:" + "d" * 64
    assert found({"env": {"DIGEST": DIGEST}, "run": f'./scripts/deploy.sh production "$DIGEST" {ported}'}) == []
    literal = "sha256:" + "a" * 64
    assert (
        found({"env": {"DIGEST": DIGEST}, "run": f'./scripts/deploy.sh production "$DIGEST" intake:release@{literal}'})
        == []
    )
    assert found({"uses": "acme-law/deploy@" + "0" * 40, "with": {"image": f"intake@{DIGEST}"}}) == []


def test_every_command_that_deploys_reads_the_digest_however_the_run_is_written():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")

    def found(run, **env):
        step = {"env": {"DIGEST": DIGEST, **env}, "run": run}
        live = job(step, environment="production", needs=["build", "stage"])
        return promotion_problems(pipeline(stage=staging, live=live))

    missing = "live does not deploy needs.build.outputs.digest."
    for run in (
        './scripts/deploy.sh \\\n  production "$DIGEST"',
        './scripts/deploy.sh "production;uk" "$DIGEST"',
        './scripts/deploy.sh production "${DIGEST:?the build gave no digest}"',
        'REGION=eu-west-2 ./scripts/deploy.sh production "$DIGEST"',
        'set -eu\n./scripts/deploy.sh production "$DIGEST"  # the tested image',
    ):
        assert found(run) == [], run
    for run in (
        'echo "deploy $DIGEST" && ./scripts/deploy.sh production "$IMAGE"',
        './scripts/deploy.sh production "$IMAGE" # $DIGEST',
        './scripts/deploy.sh staging "$DIGEST"\n./scripts/deploy.sh production "$IMAGE"',
        "./scripts/deploy.sh production '$DIGEST'",
    ):
        assert found(run, IMAGE="${{ inputs.image }}") == [missing], run


def test_a_job_that_deploys_without_deploy_sh_is_refused_whatever_reads_the_digest():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
    missing = ["live does not deploy needs.build.outputs.digest."]
    for run in (
        'cd deploy && ./run.sh "$DIGEST"',
        'SAVED="$DIGEST"',
        'export SAVED="$DIGEST"',
        '/bin/echo "$DIGEST"',
        'test -n "$DIGEST" && kubectl set image deploy/intake intake=$IMAGE',
        'echo "deploy $DIGEST"',
        './scripts/deploy.sh p "$DIGEST"\n./scripts/dep\\\nloy.sh production "$IMAGE"',
        'dep\\\nloy.sh production "$IMAGE"\n./run.sh "$DIGEST"',
        # A deploy script after a NAME=value setting is still the deploy, so another program's digest does not count.
        'REGION=eu-west-2 ./scripts/deploy.sh production "$IMAGE"\n./run.sh "$DIGEST"',
    ):
        live = job({"env": {"DIGEST": DIGEST}, "run": run}, environment="production", needs=["build", "stage"])
        assert promotion_problems(pipeline(stage=staging, live=live)) == missing, run


def test_a_wrapper_before_deploy_sh_does_not_hide_it():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
    missing = "live does not deploy needs.build.outputs.digest."
    for run in (
        'sudo ./deploy.sh production "$IMAGE" && ./deploy.sh production "$DIGEST"',
        'env A=1 ./deploy.sh production "$IMAGE"; ./deploy.sh production "$DIGEST"',
        'nohup ./deploy.sh production "$IMAGE"\n./deploy.sh production "$DIGEST"',
    ):
        live = job({"env": {"DIGEST": DIGEST}, "run": run}, environment="production", needs=["build", "stage"])
        assert promotion_problems(pipeline(stage=staging, live=live)) == [missing], run
    tagged = job(
        {"env": {"DIGEST": DIGEST}, "run": 'sudo -E ./scripts/deploy.sh production intake:latest "$DIGEST"'},
        environment="production",
        needs=["build", "stage"],
    )
    assert promotion_problems(pipeline(stage=staging, live=tagged)) == [
        "live deploys intake:latest, a tag that can be pushed again; deploy the digest."
    ]


def test_a_wrapper_option_that_takes_a_value_is_skipped_with_its_value():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")

    def found(run):
        live = job({"env": {"DIGEST": DIGEST}, "run": run}, environment="production", needs=["build", "stage"])
        return promotion_problems(pipeline(stage=staging, live=live))

    missing = ["live does not deploy needs.build.outputs.digest."]
    for run in (
        'sudo -u deployer ./scripts/deploy.sh production "$DIGEST"',
        'sudo -udeployer ./scripts/deploy.sh production "$DIGEST"',
        'sudo --user=deployer -E ./scripts/deploy.sh production "$DIGEST"',
        'sudo -g ops -D /srv ./scripts/deploy.sh production "$DIGEST"',
        'env -u HOME -C /srv ./scripts/deploy.sh production "$DIGEST"',
        'time -o deploy-time.txt -f %e ./scripts/deploy.sh production "$DIGEST"',
    ):
        assert found(run) == [], run
    for run in (
        'sudo -u deployer ./scripts/deploy.sh production "$IMAGE"; ./scripts/deploy.sh production "$DIGEST"',
        'sudo -p "Password: " ./scripts/deploy.sh production "$IMAGE"; ./scripts/deploy.sh production "$DIGEST"',
        'env -u HOME ./scripts/deploy.sh production "$IMAGE"; ./scripts/deploy.sh production "$DIGEST"',
        'time -o t.txt ./scripts/deploy.sh production "$IMAGE"; ./scripts/deploy.sh production "$DIGEST"',
        # env -S splits its value into the command: here it runs deploy.sh with $IMAGE.
        'env -S ./scripts/deploy.sh production "$IMAGE"; ./scripts/deploy.sh production "$DIGEST"',
        'env --split-string "./scripts/deploy.sh production" "$IMAGE"; ./scripts/deploy.sh production "$DIGEST"',
        # Only deploy.sh's own arguments count: here sudo and a setting read the digest, and deploy.sh gets $IMAGE.
        'sudo -u "$DIGEST" ./scripts/deploy.sh production "$IMAGE"',
        'COPY="$DIGEST" ./scripts/deploy.sh production "$IMAGE"',
    ):
        assert found(run) == missing, run
    assert found('env -S "./scripts/deploy.sh production" "$DIGEST"') == []


def test_a_backslash_at_a_line_end_joins_lines_only_where_the_shell_joins_them():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")

    def found(run):
        live = job({"env": {"DIGEST": DIGEST}, "run": run}, environment="production", needs=["build", "stage"])
        return promotion_problems(pipeline(stage=staging, live=live))

    missing = ["live does not deploy needs.build.outputs.digest."]
    for run in (
        # Inside single quotes a backslash and a new line are both kept as text.
        "./scripts/deploy.sh 'customer\\\nsite' \"$DIGEST\"",
        # Inside double quotes they are dropped, as outside quotes.
        './scripts/deploy.sh production "$DIG\\\nEST"',
    ):
        assert found(run) == [], run
    for run in (
        # An escaped backslash at the end of a line is a backslash: the new line ends the command.
        './scripts/deploy.sh production "$DIGEST" \\\\\n./scripts/deploy.sh production "$IMAGE"',
        # In single quotes the program is ./scripts/dep, a backslash, a new line and loy.sh: not deploy.sh.
        "'./scripts/dep\\\nloy.sh' production \"$DIGEST\"",
        # A comment ends at the end of its line, backslash or not.
        '# the tested image \\\n./scripts/deploy.sh production "$IMAGE"\n./scripts/deploy.sh production "$DIGEST"',
    ):
        assert found(run) == missing, run


def test_deploy_sh_after_then_or_in_brackets_on_one_line_is_still_the_deploy():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")

    def found(run):
        live = job({"env": {"DIGEST": DIGEST}, "run": run}, environment="production", needs=["build", "stage"])
        return promotion_problems(pipeline(stage=staging, live=live))

    missing = ["live does not deploy needs.build.outputs.digest."]
    for run in (
        'if [ -n "$DIGEST" ]; then ./scripts/deploy.sh production "$DIGEST"; fi',
        'for try in 1 2; do ./scripts/deploy.sh production "$DIGEST" && break; done',
        '{ ./scripts/deploy.sh production "$DIGEST"; }',
        '( ./scripts/deploy.sh production "$DIGEST" )',
        # A command substitution stays in the command around it, which is the deploy.
        'env REGION="$(printf uk)" ./scripts/deploy.sh production "$DIGEST"',
        'REGION=$(printf uk) ./scripts/deploy.sh production "$DIGEST"',
        "'./scripts/deploy.sh' production \"$DIGEST\"",
    ):
        assert found(run) == [], run
    for run in (
        'if [ -n "$DIGEST" ]; then ./scripts/deploy.sh production "$IMAGE"; fi',
        'if ./scripts/deploy.sh production "$IMAGE"; then ./scripts/deploy.sh production "$DIGEST"; fi',
        'if false; then :; else ./scripts/deploy.sh production "$IMAGE"; fi; ./scripts/deploy.sh production "$DIGEST"',
        '( ./scripts/deploy.sh production "$IMAGE" )',
        '(./scripts/deploy.sh production "$IMAGE"); ./scripts/deploy.sh production "$DIGEST"',
        'env REGION="$(printf uk)" ./scripts/deploy.sh production "$IMAGE"; ./scripts/deploy.sh production "$DIGEST"',
        'REGION=$(printf uk) ./scripts/deploy.sh production "$IMAGE"; ./scripts/deploy.sh production "$DIGEST"',
        # deploy.sh inside $( … ) is not read, so a job whose only deploy is there does not deploy the digest.
        'OUT=$(./scripts/deploy.sh production "$DIGEST")',
    ):
        assert found(run) == missing, run


def test_a_step_with_a_heredoc_that_names_deploy_sh_is_refused():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
    good = {"env": {"DIGEST": DIGEST}, "run": './scripts/deploy.sh production "$DIGEST"'}

    def found(*steps):
        live = job(*steps, environment="production", needs=["build", "stage"])
        return promotion_problems(pipeline(stage=staging, live=live))

    missing = ["live does not deploy needs.build.outputs.digest."]
    heredoc = {"env": {"DIGEST": DIGEST}, "run": 'bash <<EOF\n./scripts/deploy.sh production "$DIGEST"\nEOF'}
    assert found(heredoc) == missing
    assert found({**heredoc, "run": heredoc["run"].replace("<<EOF", '<<"EOF"')}) == missing
    assert found({"run": "bash <<'EOF'\nsh ./scripts/deploy.sh production \"$IMAGE\"\nEOF"}, good) == missing
    # A heredoc in a step that does not name deploy.sh, and <<< or << in quotes, are not read as one.
    assert found({"run": "cat <<EOF > notes.txt\nRelease notes\nEOF"}, good) == []
    for run in (
        './scripts/deploy.sh production "$DIGEST" <<< yes',
        'echo "<<EOF"; ./scripts/deploy.sh production "$DIGEST"',
        './scripts/deploy.sh production "$DIGEST" "notes <<EOF"',
        # << in arithmetic is a shift, not a heredoc.
        '(( n = 1 << 2 )); ./scripts/deploy.sh production "$DIGEST"',
    ):
        assert found({"env": {"DIGEST": DIGEST}, "run": run}) == [], run


def test_the_shell_s_quotes_escapes_and_expansions_are_read_as_the_shell_reads_them():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")

    def found(run):
        live = job({"env": {"DIGEST": DIGEST}, "run": run}, environment="production", needs=["build", "stage"])
        return promotion_problems(pipeline(stage=staging, live=live))

    missing = ["live does not deploy needs.build.outputs.digest."]
    for run in (
        './scripts/deploy.sh "customer\'s site" "$DIGEST" "manager\'s approval"',
        "./scripts/deploy.sh production \"'$DIGEST'\"",
        './scripts/deploy.sh production\\;uk "$DIGEST"',
        './scripts/deploy.sh production\\&uk "$DIGEST"',
        './scripts/deploy.sh production\\|uk "$DIGEST"',
        './scripts/deploy.sh production "$DIGEST" > deploy.log 2>&1',
        './scripts/deploy.sh 2>&1 production "$DIGEST"',
        './scripts/deploy.sh pro\\\nduction "$DIGEST"',
    ):
        assert found(run) == [], run
    for run in (
        './scripts/deploy.sh production "${DIGEST:+other-image}"',
        "./scripts/deploy.sh production \\$DIGEST",
        './deploy.sh p "$DIGEST"; echo \\\'x; ./scripts/deploy.sh production "$IMAGE"',
    ):
        assert found(run) == missing, run


def test_a_registry_with_a_port_and_a_bare_digest_are_read_for_what_they_are():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
    ported = job(
        {"run": f"echo {DIGEST}"},
        {"run": "./scripts/deploy.sh production localhost:5000/team/intake:latest"},
        environment="production",
        needs=["build", "stage"],
    )
    assert promotion_problems(pipeline(stage=staging, live=ported)) == [
        "live does not deploy needs.build.outputs.digest.",
        "live deploys localhost:5000/team/intake:latest, a tag that can be pushed again; deploy the digest.",
    ]
    word = job(
        {"env": {"DIGEST": DIGEST}, "run": './scripts/deploy.sh production sha256:latest "$DIGEST"'},
        environment="production",
        needs=["build", "stage"],
    )
    assert promotion_problems(pipeline(stage=staging, live=word)) == [
        "live deploys sha256:latest, a tag that can be pushed again; deploy the digest."
    ]
    bare = job(
        {"run": "./scripts/deploy.sh production sha256:" + "c" * 64}, environment="production", needs=["build", "stage"]
    )
    assert promotion_problems(pipeline(stage=staging, live=bare)) == [
        "live does not deploy needs.build.outputs.digest."
    ]


def test_the_digest_must_reach_the_command_that_deploys():
    latest = "./scripts/deploy.sh production acme-law/intake:latest"
    for steps in (
        ({"run": f"echo {DIGEST}"}, {"run": latest}),
        ({"env": {"DIGEST": DIGEST}, "run": latest},),
    ):
        staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
        production = job(*steps, environment="production", needs=["build", "stage"])
        found = promotion_problems(pipeline(stage=staging, live=production))
        assert "live deploys acme-law/intake:latest, a tag that can be pushed again; deploy the digest." in found
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
    unread = job(
        {"env": {"DIGEST": DIGEST}, "run": "./deploy.sh $DIGESTS"}, environment="production", needs=["build", "stage"]
    )
    assert promotion_problems(pipeline(stage=staging, live=unread)) == [
        "live does not deploy needs.build.outputs.digest."
    ]
    pinned = job(
        {"run": f"./deploy.sh production acme-law/intake:release@{DIGEST}"},
        environment="production",
        needs=["build", "stage"],
    )
    assert promotion_problems(pipeline(stage=staging, live=pinned)) == []
    braced = job(
        {"env": {"IMAGE": DIGEST}, "run": "./deploy.sh ${IMAGE}"}, environment="production", needs=["build", "stage"]
    )
    assert promotion_problems(pipeline(stage=staging, live=braced)) == []


def test_every_staging_job_must_come_before_production():
    eu = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
    uk = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging", needs="build")
    production = job({"run": f"./deploy.sh {DIGEST}"}, environment="production", needs=["build", "eu"])
    assert promotion_problems(pipeline(eu=eu, uk=uk, live=production)) == [
        "live does not wait for uk, so production can run an image staging never ran."
    ]


def test_a_deploy_job_that_does_not_wait_for_build_is_named():
    staging = job({"run": f"./deploy.sh {DIGEST}"}, environment="staging")
    production = job({"run": f"./deploy.sh {DIGEST}"}, environment="production", needs="stage")
    assert promotion_problems(pipeline(stage=staging, live=production)) == [
        "stage does not wait for build.",
        "live does not wait for build.",
    ]


# promotion_refusal: production runs only what staging ran and checked.


def test_a_digest_that_succeeded_in_staging_may_be_promoted():
    record = deploy_record("deploys.json")
    assert promotion_refusal(record, B) is None
    assert promotion_refusal(record, A) is None


def test_a_digest_that_failed_in_staging_or_never_ran_there_is_refused():
    record = deploy_record("deploys.json")
    refused = f"{C} has not deployed successfully to staging; deploy it there first."
    assert promotion_refusal(record, C) == refused
    assert promotion_refusal([], A) == f"{A} has not deployed successfully to staging; deploy it there first."


def test_a_deploy_to_production_or_of_another_digest_does_not_count():
    assert promotion_refusal([deploy("production", A)], A) is not None
    assert promotion_refusal([deploy("staging", B)], A) is not None
    assert promotion_refusal([deploy("Staging", A)], A) is not None


def test_a_later_failure_of_the_same_digest_does_not_undo_a_success():
    record = [deploy("staging", A), deploy("staging", A, "failed", at="2027-01-12T10:00:00Z")]
    assert promotion_refusal(record, A) is None
    assert promotion_refusal(list(reversed(record)), A) is None


# Deploy (given): every entry names its commit and its digest in full.


def test_a_deploy_needs_a_full_commit_a_digest_and_a_time_zone():
    for bad in ({"commit": COMMIT[:12]}, {"digest": "acme-law/intake:latest"}, {"at": datetime(2027, 1, 11)}):
        fields = {"environment": "staging", "commit": COMMIT, "digest": A, "run_id": 1, "status": "succeeded"}
        with pytest.raises(ValidationError):
            Deploy(**{**fields, "at": datetime(2027, 1, 11, tzinfo=UTC), **bad})
