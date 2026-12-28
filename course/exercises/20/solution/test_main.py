"""Tests for step 2.1. Workflow files read as data: no GitHub, no runner and no network."""

import yaml

from main import (
    load_workflow,
    order_problems,
    permission_problems,
    pin_problems,
    pull_request_target_problems,
    upstream,
    workflow_problems,
)

SHA = "3d3c42e5aac5ba805825da76410c181273ba90b1"
DIGEST = "sha256:" + "4f" * 32
MOVED = "is not pinned to a full commit SHA; a tag or a branch can be moved to other code."
PRT = (
    "on pull_request_target, checks out the pull request's own code and then runs more steps, with the base "
    "repository's secrets and token; use pull_request, or treat the code as data only."
)
NO_PERMISSIONS = (
    "The workflow sets no permissions, so its token gets the repository's default; "
    "set permissions: contents: read at the top."
)


def workflow(text):
    data = yaml.safe_load(text)
    if True in data:
        data["on"] = data.pop(True)
    return data


def job(*steps, **settings):
    return {"runs-on": "ubuntu-24.04", "steps": list(steps), **settings}


# load_workflow: YAML 1.1 reads `on` as true.


def test_the_on_key_is_read_as_text_not_as_true():
    pilot = load_workflow("ci-pilot.yml")
    assert pilot["on"] == ["push", "pull_request_target"] and True not in pilot
    assert set(load_workflow("ci.yml")["on"]) == {"push", "pull_request"}


# upstream: every job a job waits for.


def test_upstream_follows_needs_through_every_job():
    jobs = {
        "test": job(),
        "lint": job(),
        "build": job(needs=["test", "lint"]),
        "scan": job(needs="build"),
        "deploy": job(needs=["scan"]),
    }
    assert upstream({"jobs": jobs}, "deploy") == {"scan", "build", "test", "lint"}
    assert upstream({"jobs": jobs}, "scan") == {"build", "test", "lint"}
    assert upstream({"jobs": jobs}, "test") == set()


def test_upstream_keeps_an_unknown_job_and_ends_on_a_loop():
    assert upstream({"jobs": {"build": job(needs="tset")}}, "build") == {"tset"}
    loop = {"a": job(needs="b"), "b": job(needs="c"), "c": job(needs="a")}
    assert upstream({"jobs": loop}, "a") == {"b", "c"}


# pin_problems: only a full commit SHA names one commit for ever.


def test_a_full_commit_sha_is_pinned():
    steps = [{"uses": f"actions/checkout@{SHA}"}, {"uses": f"github/codeql-action/upload-sarif@{SHA}"}, {"run": "x"}]
    assert pin_problems({"jobs": {"test": job(*steps)}}) == []


def test_a_tag_a_branch_a_short_sha_or_no_ref_is_not_pinned():
    steps = [
        {"uses": "actions/checkout@v7"},
        {"uses": "actions/checkout@v7.0.1"},
        {"uses": "docker/build-push-action@master"},
        {"uses": f"actions/checkout@{SHA[:7]}"},
        {"uses": f"actions/checkout@{SHA.upper()}"},
        {"uses": f"actions/checkout@{SHA}0"},
        {"uses": "actions/checkout"},
        {"uses": SHA},
    ]
    assert pin_problems({"jobs": {"build": job(*steps)}}) == [f"build: {step['uses']} {MOVED}" for step in steps]


def test_the_ref_is_what_follows_the_last_at():
    steps = [{"uses": f"acme-law/actions@{SHA}@v1"}, {"uses": f"acme-law/actions@v1@{SHA}"}]
    assert pin_problems({"jobs": {"test": job(*steps)}}) == [f"test: acme-law/actions@{SHA}@v1 {MOVED}"]


def test_a_local_action_is_fine_and_a_docker_action_needs_a_digest():
    steps = [
        {"uses": "./.github/actions/setup"},
        {"uses": f"docker://alpine@{DIGEST}"},
        {"uses": "docker://alpine:3.22"},
        {"uses": f"docker://{DIGEST}"},
        {"uses": "docker://alpine@sha256:4f4f"},
        {"uses": f"docker://alpine@{DIGEST}0"},
    ]
    assert pin_problems({"jobs": {"tools": job(*steps)}}) == [
        "tools: docker://alpine:3.22 is not pinned to a digest.",
        f"tools: docker://{DIGEST} is not pinned to a digest.",
        "tools: docker://alpine@sha256:4f4f is not pinned to a digest.",
        f"tools: docker://alpine@{DIGEST}0 is not pinned to a digest.",
    ]


def test_a_reusable_workflow_is_pinned_too_and_jobs_come_in_order():
    jobs = {
        "release": {"uses": "acme-law/workflows/.github/workflows/release.yml@main"},
        "test": job({"uses": "actions/setup-python@v7"}),
        "local": {"uses": "./.github/workflows/local.yml"},
        "shared": {"uses": f"acme-law/workflows/.github/workflows/release.yml@{SHA}"},
    }
    assert pin_problems({"jobs": jobs}) == [
        f"release: acme-law/workflows/.github/workflows/release.yml@main {MOVED}",
        f"test: actions/setup-python@v7 {MOVED}",
    ]


# permission_problems: the token holds no more than the jobs need.


def test_the_workflow_must_set_its_permissions():
    assert permission_problems({"jobs": {"test": job()}}) == [NO_PERMISSIONS]


def test_read_only_permissions_for_the_workflow_are_fine():
    for top in ({"contents": "read"}, "read-all", {}, {"contents": "read", "issues": "none"}):
        assert permission_problems({"permissions": top, "jobs": {"test": job()}}) == [], top


def test_write_for_every_job_is_refused():
    assert permission_problems({"permissions": "write-all", "jobs": {}}) == [
        "The workflow grants write-all to every job; set permissions: contents: read at the top."
    ]
    top = {"contents": "write", "id-token": "write", "issues": "read"}
    assert permission_problems({"permissions": top, "jobs": {}}) == [
        "The workflow grants contents: write to every job; grant it only to the job that needs it.",
        "The workflow grants id-token: write to every job; grant it only to the job that needs it.",
    ]


def test_a_job_may_write_only_what_one_of_its_steps_needs():
    signs_in = job({"uses": f"aws-actions/configure-aws-credentials@{SHA}"}, permissions={"id-token": "write"})
    azure = job({"uses": "azure/login@v3"}, permissions={"id-token": "write", "contents": "read"})
    pushes = job({"uses": f"docker/build-push-action@{SHA}"}, permissions={"packages": "write"})
    sarif = job({"uses": f"github/codeql-action/upload-sarif@{SHA}"}, permissions={"security-events": "write"})
    # GitHub does not count case in an action's name, and many Azure samples write Azure/login.
    capital = job({"uses": f"Azure/login@{SHA}"}, permissions={"id-token": "write"})
    jobs = {"deploy": signs_in, "azure": azure, "push": pushes, "sarif": sarif, "capital": capital}
    assert permission_problems({"permissions": {"contents": "read"}, "jobs": jobs}) == []


def test_a_write_no_step_needs_is_named_job_by_job():
    jobs = {
        "scan": job(
            {"uses": f"aquasecurity/trivy-action@{SHA}"},
            {"run": "echo azure/login"},
            permissions={"contents": "read", "security-events": "write", "id-token": "write"},
        ),
        "build": job({"uses": f"docker/build-push-action@{SHA}"}, permissions={"id-token": "write"}),
        "notes": job({"uses": f"actions/checkout@{SHA}"}, permissions={"contents": "write"}),
        "all": job(permissions="write-all"),
        "none": job(permissions={}),
    }
    assert permission_problems({"permissions": {"contents": "read"}, "jobs": jobs}) == [
        "scan: security-events: write is not needed by any step of this job.",
        "scan: id-token: write is not needed by any step of this job.",
        "build: id-token: write is not needed by any step of this job.",
        "notes: contents: write is not needed by any step of this job.",
        "all: write-all gives this job every permission; name only what it needs.",
    ]


# pull_request_target_problems: the pull request's own code never runs with the base repository's secrets.

HEAD_SHA = "${{ github.event.pull_request.head.sha }}"


def test_checking_out_the_pull_requests_code_and_running_it_is_refused():
    jobs = {
        "test": job({"uses": f"actions/checkout@{SHA}", "with": {"ref": HEAD_SHA}}, {"run": "pytest"}),
        "label": job({"uses": f"actions/labeler@{SHA}"}),
        "fork": job(
            {
                "uses": "actions/checkout@v7",
                "with": {"repository": "${{ github.event.pull_request.head.repo.full_name }}"},
            },
            {"uses": f"actions/setup-python@{SHA}"},
        ),
        "branch": job({"uses": f"actions/checkout@{SHA}", "with": {"ref": "${{ github.head_ref }}"}}, {"run": "make"}),
        "cli": job({"run": "gh pr checkout ${{ github.event.number }}"}, {"run": "npm install"}),
        "fetch": job({"run": "git fetch origin refs/pull/7/head"}, {"run": "make"}),
        "twice": job(
            {"uses": f"actions/checkout@{SHA}", "with": {"ref": HEAD_SHA}},
            {"run": "pytest"},
            {"uses": f"actions/checkout@{SHA}", "with": {"ref": HEAD_SHA}},
        ),
    }
    found = pull_request_target_problems({"on": {"pull_request_target": {}}, "jobs": jobs})
    assert found == [f"{name}: {PRT}" for name in ("test", "fork", "branch", "cli", "fetch", "twice")]


def test_the_merge_ref_the_merge_commit_and_a_fetch_by_number_are_the_pull_requests_code():
    # The forms most often seen in real pwn-request reports: GitHub's merge of the pull request into the base is
    # still the pull request's code.
    number = "${{ github.event.pull_request.number }}"
    jobs = {
        "merge": job(
            {"uses": f"actions/checkout@{SHA}", "with": {"ref": f"refs/pull/{number}/merge"}}, {"run": "make"}
        ),
        "sha": job(
            {"uses": f"actions/checkout@{SHA}", "with": {"ref": "${{ github.event.pull_request.merge_commit_sha }}"}},
            {"run": "make test"},
        ),
        "head": job({"uses": f"Actions/Checkout@{SHA}", "with": {"ref": "pull/7/head"}}, {"run": "make"}),
        "fetch": job(
            {"run": "git fetch origin pull/${{ github.event.number }}/head && git checkout FETCH_HEAD"},
            {"run": "make test"},
        ),
    }
    found = pull_request_target_problems({"on": "pull_request_target", "jobs": jobs})
    assert found == [f"{name}: {PRT}" for name in ("merge", "sha", "head", "fetch")]


def test_a_run_step_that_brings_in_the_head_the_branch_or_the_fork_is_the_pull_requests_code():
    checkout = {"uses": f"actions/checkout@{SHA}"}
    fork = "${{ github.event.pull_request.head.repo.full_name }}"
    jobs = {
        "sha": job(
            checkout,
            {"run": "git fetch origin ${{ github.event.pull_request.head.sha }} && git checkout FETCH_HEAD"},
            {"run": "make test"},
        ),
        "branch": job(checkout, {"run": "git checkout ${{ github.head_ref }}"}, {"run": "npm ci"}),
        "clone": job({"run": f"git clone https://github.com/{fork} pr && cd pr && make"}),
        "cli": job({"run": "gh pr checkout ${{ github.event.number }} && python main.py"}),
        "lines": job({"run": "gh pr checkout 7\npython main.py"}),
    }
    found = pull_request_target_problems({"on": "pull_request_target", "jobs": jobs})
    assert found == [f"{name}: {PRT}" for name in ("sha", "branch", "clone", "cli", "lines")]


def test_bracket_indexing_and_a_formatted_ref_are_the_pull_requests_code_too():
    checkout = f"actions/checkout@{SHA}"
    jobs = {
        "bracket": job(
            {"uses": checkout, "with": {"ref": "${{ github.event.pull_request.head['sha'] }}"}}, {"run": "make"}
        ),
        "all": job(
            {"uses": checkout, "with": {"ref": "${{ github['event']['pull_request']['head']['sha'] }}"}},
            {"run": "make"},
        ),
        "branch": job({"run": 'git checkout ${{ github["head_ref"] }}'}, {"run": "make"}),
        "format": job(
            {"uses": checkout, "with": {"ref": "${{ format('refs/pull/{0}/merge', github.event.number) }}"}},
            {"run": "make"},
        ),
    }
    found = pull_request_target_problems({"on": "pull_request_target", "jobs": jobs})
    assert found == [f"{name}: {PRT}" for name in ("bracket", "all", "branch", "format")]


def test_the_pull_requests_code_through_env_or_the_runners_variable_is_its_code_too():
    head = "${{ github.event.pull_request.head.sha }}"
    checkout = f"actions/checkout@{SHA}"
    jobs = {
        "step-env": job(
            {"env": {"HEAD": head}, "run": "git fetch origin $HEAD && git checkout $HEAD"}, {"run": "make"}
        ),
        "braced": job({"env": {"HEAD": head}, "run": 'git fetch origin "${HEAD}"'}, {"run": "make"}),
        "variable": job({"run": 'git fetch origin "$GITHUB_HEAD_REF" && git checkout FETCH_HEAD'}, {"run": "make"}),
        "job-env": {
            **job({"uses": checkout, "with": {"ref": "${{ env.PR_SHA }}"}}, {"run": "make"}),
            "env": {"PR_SHA": head},
        },
        "workflow-env": job({"run": "git checkout $BRANCH"}, {"run": "make"}),
        "capitals": job({"uses": checkout, "with": {"ref": "${{ GITHUB.HEAD_REF }}"}}, {"run": "make"}),
    }
    workflow = {"on": "pull_request_target", "env": {"BRANCH": "${{ github.head_ref }}"}, "jobs": jobs}
    assert pull_request_target_problems(workflow) == [f"{name}: {PRT}" for name in jobs]


def test_a_name_that_holds_something_else_is_not_the_pull_requests_code():
    jobs = {
        "other": job({"env": {"HEAD": "${{ github.sha }}"}, "run": "git checkout $HEAD"}, {"run": "make"}),
        "unread": job(
            {"env": {"HEAD": "${{ github.event.pull_request.head.sha }}"}, "run": "echo $HEADS"}, {"run": "make"}
        ),
    }
    assert pull_request_target_problems({"on": "pull_request_target", "jobs": jobs}) == []


def test_every_way_to_join_two_commands_counts_as_running_more():
    jobs = {
        "semicolon": job({"run": "gh pr checkout 7; make"}),
        "background": job({"run": "gh pr checkout 7 & make"}),
        "pipe": job({"run": "gh pr checkout 7 | tee log"}),
        "or": job({"run": "gh pr checkout 7 || make"}),
    }
    found = pull_request_target_problems({"on": "pull_request_target", "jobs": jobs})
    assert found == [f"{name}: {PRT}" for name in jobs]


def test_the_pull_requests_code_brought_in_last_and_alone_is_data_only():
    jobs = {
        "checkout": job({"run": "make"}, {"uses": f"actions/checkout@{SHA}", "with": {"ref": HEAD_SHA}}),
        "fetch": job({"run": "make"}, {"run": "git fetch origin ${{ github.event.pull_request.head.sha }}"}),
    }
    assert pull_request_target_problems({"on": "pull_request_target", "jobs": jobs}) == []


def test_the_base_code_or_the_pull_requests_code_as_data_only_is_fine():
    jobs = {
        "base": job({"uses": f"actions/checkout@{SHA}"}, {"run": "make"}),
        "comment": job({"run": "gh pr comment ${{ github.event.number }} --body thanks"}, {"run": "echo done"}),
        "data": job({"run": "echo first"}, {"uses": f"actions/checkout@{SHA}", "with": {"ref": HEAD_SHA}}),
        "sha": job({"uses": f"actions/checkout@{SHA}", "with": {"ref": "${{ github.sha }}"}}, {"run": "make"}),
    }
    assert pull_request_target_problems({"on": "pull_request_target", "jobs": jobs}) == []


def test_without_pull_request_target_the_head_is_safe_to_run():
    jobs = {"test": job({"uses": f"actions/checkout@{SHA}", "with": {"ref": HEAD_SHA}}, {"run": "pytest"})}
    assert pull_request_target_problems({"on": ["pull_request", "push"], "jobs": jobs}) == []
    assert pull_request_target_problems({"on": ["push", "pull_request_target"], "jobs": jobs}) == [f"test: {PRT}"]


# order_problems: test, then build, then scan.


def test_build_waits_for_test_and_scan_for_build():
    jobs = {"test": job(), "build": job(needs="test"), "scan": job(needs=["build"])}
    assert order_problems({"jobs": jobs}) == []
    jobs = {"test": job(), "lint": job(), "build": job(needs=["lint", "test"]), "scan": job(needs="build")}
    assert order_problems({"jobs": jobs}) == []


def test_a_job_that_does_not_wait_is_named():
    jobs = {"test": job(), "build": job(), "scan": job(needs="test")}
    assert order_problems({"jobs": jobs}) == [
        "build does not wait for test: add it to needs.",
        "scan does not wait for build: add it to needs.",
    ]


def test_waiting_through_another_job_counts():
    jobs = {"test": job(), "image": job(needs="test"), "build": job(needs="image"), "scan": job(needs="build")}
    assert order_problems({"jobs": jobs}) == []


def test_a_missing_job_is_named():
    assert order_problems({"jobs": {"test": job(), "build": job(needs="test")}}) == ["The workflow has no scan job."]
    assert order_problems({"jobs": {"scan": job()}}) == [
        "The workflow has no build job.",
        "The workflow has no test job.",
        "The workflow has no build job.",
    ]


# workflow_problems: the two workflows beside this file.


def test_the_pilots_workflow_has_eleven_problems_in_order():
    assert workflow_problems(load_workflow("ci-pilot.yml")) == [
        f"test: actions/checkout@v4 {MOVED}",
        f"test: actions/setup-python@v5 {MOVED}",
        f"build: actions/checkout@v4 {MOVED}",
        f"build: docker/build-push-action@master {MOVED}",
        f"scan: aquasecurity/trivy-action@0.28.0 {MOVED}",
        "The workflow grants write-all to every job; set permissions: contents: read at the top.",
        "scan: security-events: write is not needed by any step of this job.",
        "scan: id-token: write is not needed by any step of this job.",
        f"test: {PRT}",
        "build does not wait for test: add it to needs.",
        "scan does not wait for build: add it to needs.",
    ]


def test_the_courses_workflow_has_none():
    assert workflow_problems(load_workflow("ci.yml")) == []


def test_a_workflow_with_no_jobs_names_the_missing_ones():
    assert workflow_problems(workflow("on: push\npermissions: {}\njobs: {}\n")) == [
        "The workflow has no build job.",
        "The workflow has no test job.",
        "The workflow has no scan job.",
        "The workflow has no build job.",
    ]
