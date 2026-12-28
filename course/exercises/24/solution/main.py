"""Step 2.3: environments, approvals and promotion. Staging, then production with a person who approves; the image
tested in staging is the one production runs, named by its digest and never built again.

Everything here reads files beside this one: a recorded GitHub answer, a workflow and a deploy record. No GitHub, no
cloud and no network. Run it with `python main.py`.
"""

import json
import re
import shlex
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import yaml  # type: ignore[import-untyped]
from pydantic import AwareDatetime, BaseModel, Field

HERE = Path(__file__).parent

# A full commit SHA (step 2.1) and an image digest (step 1.1).
FULL_SHA = r"^[0-9a-f]{40}$"
DIGEST = r"^sha256:[0-9a-f]{64}$"
# The workflow expression that names the digest the build job pushed. Spaces inside ${{ }} do not matter to GitHub.
BUILT_DIGEST = re.compile(r"\$\{\{\s*needs\.build\.outputs\.digest\s*\}\}")
# Commands and actions that build an image. A job that promotes an image runs none of them. "docker build" is also
# the start of "docker buildx build".
BUILDS = ("docker build", "docker image build")
BUILD_ACTIONS = frozenset({"docker/build-push-action"})
# An image named by a tag, such as intake:latest, acme-law/intake:latest, localhost:5000/team/intake:latest or
# acme-law/intake:${{ github.sha }}: a name (after a registry's host and port, if it has one), ":", and a tag or an
# expression. A tag can be pushed again to another image, so a deploy never names one on its own. A tag followed by
# "@" and a digest (acme-law/intake:release@sha256:…, or @${{ … }}) is pinned by the digest, and is not matched; nor
# is a digest itself (sha256:…), which is refused, if at all, for not being the built one.
IMAGE_TAG = re.compile(
    r"(?<![\w.:/-])(?!sha256:[0-9a-f]{64}(?![\w.-]))(?:[\w.-]+:\d+/)?[\w.-]+(?:/[\w.-]+)*:(?:\w[\w.-]*|\$\{\{[^}]*\}\})(?![\w./-]|@)"
)
# The firm's deploy program: a command deploys when its first word (after any NAME=value settings) is a path to it.
DEPLOY_PROGRAM = "deploy.sh"
# An action that deploys: one whose name has the word deploy in it.
DEPLOY_ACTION = re.compile(r"\bdeploy\b", re.IGNORECASE)
# Words that run the command after them: `sudo ./deploy.sh …` still runs deploy.sh. Their own options (-E, -i) and,
# after env, its NAME=value settings are skipped too.
WRAPPERS = frozenset({"env", "sudo", "exec", "command", "time", "nohup"})
# The options of a wrapper that take the next word as their value: `sudo -u deployer ./deploy.sh` runs deploy.sh as
# the user deployer, so deployer is skipped with -u. Written as one word (-udeployer, --user=deployer), an option is
# one word to skip. env's -S (--split-string) is apart: its value is the command itself, split into words
# (SPLIT_STRING). From sudo's manual (https://www.sudo.ws/docs/man/sudo.man/), GNU env's
# (https://www.gnu.org/software/coreutils/manual/html_node/env-invocation.html) and GNU time's
# (https://www.gnu.org/software/time/).
VALUE_OPTIONS = {
    "sudo": frozenset(
        {"-u", "--user", "-g", "--group", "-h", "--host", "-p", "--prompt", "-C", "--close-from"}
        | {"-D", "--chdir", "-T", "--command-timeout", "-U", "--other-user"}
    ),
    "env": frozenset({"-u", "--unset", "-C", "--chdir"}),
    "time": frozenset({"-o", "--output", "-f", "--format"}),
}
SPLIT_STRING = frozenset({"-S", "--split-string"})
# The shell's own words that come before a command on the same line: `then ./deploy.sh …` and `{ ./deploy.sh …; }`
# run deploy.sh. ( is cut at in `commands`, so it never starts a word.
SHELL_WORDS = frozenset({"if", "then", "elif", "else", "while", "until", "do", "!", "{"})
# A heredoc: `<<EOF` (or <<-EOF, <<'EOF', <<"EOF"), then lines that the command reads as its input, up to a line
# `EOF`. Its word starts with a letter or _, so `1 << 2`, a shift in arithmetic, is not one, and nor is `<<<`, a
# one-line string. The lines are text to the shell, and the check does not read them (see has_heredoc).
HEREDOC = re.compile(r"(?<!<)<<-?[ \t]*['\"]?[A-Za-z_]")


class Deploy(BaseModel):
    """One deployment in the firm's deploy record: which commit's image went where, when, from which run, and whether
    it and its checks afterwards succeeded."""

    environment: str
    commit: str = Field(pattern=FULL_SHA)
    digest: str = Field(pattern=DIGEST)
    run_id: int
    at: AwareDatetime
    status: Literal["succeeded", "failed"]


def load(name: str) -> Any:
    """A file beside this one: JSON, or YAML for a workflow. A workflow's `on:` key is put back under "on" (PyYAML
    reads it as True, as step 2.1 explains)."""
    text = (HERE / name).read_text(encoding="utf-8")
    if not name.endswith((".yml", ".yaml")):
        return json.loads(text)
    workflow: dict[Any, Any] = yaml.safe_load(text)
    if True in workflow:
        workflow["on"] = workflow.pop(True)
    return workflow


def deploy_record(name: str) -> list[Deploy]:
    """The deploys in a recorded deploy record beside this one, in the file's order."""
    return [Deploy.model_validate(entry) for entry in load(name)["deploys"]]


def environment_name(job: dict[str, Any]) -> str | None:
    """The environment a job deploys to: `environment` is a name, or a mapping with a `name` (and a `url`)."""
    value = job.get("environment")
    return str(value.get("name")) if isinstance(value, dict) else None if value is None else str(value)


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


def needs(job: dict[str, Any]) -> list[str]:
    """The jobs a job waits for directly."""
    value = job.get("needs") or []
    return [value] if isinstance(value, str) else [str(item) for item in value]


def commands(run: str) -> list[str]:
    """The shell commands of a `run`, as the shell cuts them, empty ones left out:
    - a backslash at the end of a line joins it to the next, with nothing between, outside quotes and inside double
      quotes; inside single quotes both stay as text. An escaped backslash (`\\\\`) at the end of a line is a
      backslash, and the new line after it ends the command;
    - outside quotes a backslash keeps the next character as text (`production\\;uk` is one word), and inside double
      quotes an apostrophe is plain text;
    - the text is cut at &&, &, ||, |, ; and new lines outside quotes, but not at the & of a redirect such as 2>&1
      or &>;
    - it is cut at ( and ) outside quotes, so `( ./deploy.sh … )` holds the command ./deploy.sh. A command
      substitution, $( … ) or backticks, is not read: the $( and the backticks stay in the command around them;
    - a # that starts a word outside quotes starts a comment, which is dropped."""
    found: list[str] = []
    current: list[str] = []
    quote = ""
    index = 0
    while index < len(run):
        char = run[index]
        after = run[index + 1] if index + 1 < len(run) else ""
        cut = False
        if quote == "'":
            current.append(char)
            if char == "'":
                quote = ""
        elif char == "\\" and after == "\n":
            index += 2
            continue
        elif char == "\\" and after:
            current += [char, after]
            index += 1
        elif quote:
            current.append(char)
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
            current.append(char)
        elif char == "#" and (not current or current[-1].isspace()):
            while index < len(run) and run[index] != "\n":
                index += 1
            continue
        elif char == "&" and ((current and current[-1] in "<>") or after == ">"):
            current.append(char)
        elif char == "$" and after == "(":
            current += [char, after]
            index += 1
        elif char in "()":
            cut = True
        elif char in "&|;\n":
            cut = True
            if after == char and char in "&|":
                index += 1
        else:
            current.append(char)
        if cut:
            found.append("".join(current))
            current = []
        index += 1
    found.append("".join(current))
    return [command.strip() for command in found if command.strip()]


def shell_text(command: str) -> str:
    """A command with what the shell does not expand blanked out: single-quoted spans (outside double quotes), and a
    character after a backslash (`\\$DIGEST` is the text $DIGEST). Double quotes and what is in them stay."""
    out: list[str] = []
    quote = ""
    index = 0
    while index < len(command):
        char = command[index]
        if quote == "'":
            out.append("_" if char != "'" else char)
            if char == "'":
                quote = ""
        elif char == "\\" and index + 1 < len(command):
            out.append("__")
            index += 1
        elif char == '"':
            quote = "" if quote == '"' else '"'
            out.append(char)
        elif char == "'" and not quote:
            quote = "'"
            out.append(char)
        else:
            out.append(char)
        index += 1
    return "".join(out)


def program(command: str) -> str:
    """The program a command runs, as the shell reads words (quotes taken off): its first word after any SHELL_WORDS,
    any NAME=value settings and any WRAPPERS with their options (an option in VALUE_OPTIONS with the word after it),
    and env's own settings, or "" when there is none. After env's -S, the word after it is split into words, which
    come first: `env -S './deploy.sh p' "$DIGEST"` runs ./deploy.sh."""
    words = split(command)
    wrapper = ""
    while words:
        if wrapper == "env" and words[0] in SPLIT_STRING:
            words = split(words[1]) + words[2:] if len(words) > 1 else []
        elif words[0] in VALUE_OPTIONS.get(wrapper, ()):
            words = words[2:]
        elif re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]) or words[0].startswith("-"):
            words = words[1:]
        elif words[0] in WRAPPERS:
            wrapper = words[0]
            words = words[1:]
        elif words[0] in SHELL_WORDS:
            words = words[1:]
        else:
            break
    return words[0] if words else ""


def split(text: str) -> list[str]:
    """A command's words as the shell splits them, quotes taken off; split at spaces when a quote is not closed."""
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def deploys_with(command: str) -> bool:
    """True when a command runs the firm's deploy program: its program is DEPLOY_PROGRAM or a path ending in it."""
    name = program(command)
    return name == DEPLOY_PROGRAM or name.endswith("/" + DEPLOY_PROGRAM)


def arguments(command: str) -> str:
    """The text of a command after its program's first appearance in it (program), or "" when the program is not
    written there as it is (as in `./dep\\loy.sh`), so nothing before the program counts as its arguments. A quote
    around the program (`'./deploy.sh'`) is part of the program, not of its arguments."""
    name = program(command)
    at = command.find(name) if name else -1
    if at < 0:
        return ""
    end = at + len(name)
    if at > 0 and command[at - 1] in "'\"" and command[end : end + 1] == command[at - 1]:
        end += 1
    return command[end:]


def reads_digest(command: str, step: dict[str, Any]) -> bool:
    """True when a command hands the shell the built digest: it holds BUILT_DIGEST (GitHub puts the value in before
    the shell runs), or it reads, where the shell expands it (shell_text), a name the step's `env` maps to
    BUILT_DIGEST: $NAME, ${NAME}, or ${NAME:?message}, ${NAME:-default} and ${NAME:=default}, which give the value
    when it is set. ${NAME:+other} gives `other`, not the digest; '$DIGEST' in single quotes is the text $DIGEST.
    Only deploy.sh's own arguments count, the text after its program (arguments): in `sudo -u "$DIGEST" ./deploy.sh
    p "$IMAGE"` sudo reads the digest, and deploy.sh never gets it."""
    command = arguments(command)
    if BUILT_DIGEST.search(command):
        return True
    text = shell_text(command)
    names = [str(name) for name, value in (step.get("env") or {}).items() if BUILT_DIGEST.search(str(value))]
    return any(
        re.search(rf"\$(?:{re.escape(name)}\b|\{{{re.escape(name)}(?::?[?=-][^}}]*)?\}})", text) for name in names
    )


def has_heredoc(run: str) -> bool:
    """True when a `run` holds a heredoc (HEREDOC) where the shell reads it: outside quotes and comments."""
    return any(HEREDOC.search(re.sub(r'"[^"]*"', '"_"', shell_text(command))) for command in commands(run))


def deploys(step: dict[str, Any]) -> bool:
    """True when a step deploys: it uses an action with DEPLOY_ACTION in its name (without its ref), a command of its
    `run` runs the deploy program (deploys_with), or its `run` holds a heredoc and names DEPLOY_PROGRAM anywhere, as
    in `bash <<EOF` with ./deploy.sh on the lines after it."""
    action = str(step.get("uses", "")).rpartition("@")[0]
    if DEPLOY_ACTION.search(action):
        return True
    run = str(step.get("run", ""))
    if has_heredoc(run) and DEPLOY_PROGRAM in run:
        return True
    return any(deploys_with(command) for command in commands(run))


def uses_digest(step: dict[str, Any]) -> bool:
    """True when a step that deploys hands it the built digest: one of its `with` values holds BUILT_DIGEST (a deploy
    action's input); or every command of its `run` that runs the deploy program reads the digest (reads_digest). A
    digest echoed by another command, in a comment, or by another step does not count. A `run` with a heredoc is
    not read, so it never counts."""
    if any(BUILT_DIGEST.search(str(value)) for value in (step.get("with") or {}).values()):
        return True
    run = str(step.get("run", ""))
    if has_heredoc(run):
        return False
    deploying = [command for command in commands(run) if deploys_with(command)]
    return bool(deploying) and all(reads_digest(command, step) for command in deploying)


def environment_problems(answer: dict[str, Any]) -> list[str]:
    """What the repository's environments, as GitHub's REST API lists them, leave open. Empty means none.

    `answer` is the reply to GET /repos/{owner}/{repo}/environments: `environments`, each with a `name`,
    `protection_rules` (each with a `type`: "required_reviewers" with `reviewers` and `prevent_self_review`,
    "wait_timer", "branch_policy") and `deployment_branch_policy` (null, or `protected_branches` and
    `custom_branch_policies`, true or false). In this order:
    1. "There is no staging environment." and "There is no production environment." for each that is missing.
    2. For production, when it exists, each that applies, in this order:
       - no required_reviewers rule with at least one reviewer: "production has no required reviewers, so anyone who
         can run the workflow can deploy to it."
       - a required_reviewers rule without prevent_self_review: "production lets whoever started a deployment approve
         it; turn on prevent self-review."
       - deployment_branch_policy null, or with both of its settings false: "production can be deployed from any
         branch; allow protected branches only."
    """
    found = {str(environment["name"]): environment for environment in answer.get("environments") or []}
    problems = [f"There is no {name} environment." for name in ("staging", "production") if name not in found]
    production = found.get("production")
    if production is None:
        return problems
    rules = [rule for rule in production.get("protection_rules") or [] if rule.get("type") == "required_reviewers"]
    if not any(rule.get("reviewers") for rule in rules):
        problems.append("production has no required reviewers, so anyone who can run the workflow can deploy to it.")
    if not all(rule.get("prevent_self_review") for rule in rules):
        problems.append("production lets whoever started a deployment approve it; turn on prevent self-review.")
    branches = production.get("deployment_branch_policy") or {}
    if not (branches.get("protected_branches") or branches.get("custom_branch_policies")):
        problems.append("production can be deployed from any branch; allow protected branches only.")
    return problems


def promotion_problems(workflow: dict[str, Any]) -> list[str]:
    """What stops the workflow promoting one tested image from staging to production. Empty means none.

    The deploy jobs are the jobs whose environment_name is "staging" or "production". In this order:
    1. "No job deploys to staging." and "No job deploys to production." for each that no job does.
    2. For each deploy job, in the file's order, each that applies:
       - one of its steps builds an image (a `run` holding one of BUILDS, or a `uses` of an action in
         BUILD_ACTIONS, whatever the ref, its name compared in lower case): "<job> builds an image; deploy the digest
         the build job pushed."
       - the built digest does not reach what deploys: the job has no step that deploys (deploys), or one of them
         does not use it (uses_digest): "<job> does not deploy needs.build.outputs.digest."
       - for each image named by a tag (IMAGE_TAG) in a deploying step's `run`, `with` or `env` values, once each, in
         order: "<job> deploys <image>, a tag that can be pushed again; deploy the digest."
       - it does not wait for build (upstream): "<job> does not wait for build."; or else it names BUILT_DIGEST
         anywhere (a `run`, `with` or `env` value) and build is not in its own needs: "<job> reads
         needs.build.outputs.digest but does not need build directly, so the value is empty." GitHub's needs
         context holds only the jobs a job needs directly.
    3. When both exist: for each job that deploys to production and does not wait for every job that deploys to
       staging: "<job> does not wait for <staging job>, so production can run an image staging never ran."
    """
    jobs: dict[str, Any] = workflow.get("jobs") or {}
    deployers = {name: environment_name(job) for name, job in jobs.items()}
    staging = [name for name, environment in deployers.items() if environment == "staging"]
    production = [name for name, environment in deployers.items() if environment == "production"]
    problems = [
        f"No job deploys to {env}." for env, found in (("staging", staging), ("production", production)) if not found
    ]
    for name in (job for job in jobs if job in staging or job in production):
        steps = jobs[name].get("steps") or []
        runs = [str(step.get("run", "")) for step in steps]
        uses = {str(step["uses"]).rpartition("@")[0].lower() for step in steps if "@" in str(step.get("uses", ""))}
        if any(command in run for run in runs for command in BUILDS) or uses & BUILD_ACTIONS:
            problems.append(f"{name} builds an image; deploy the digest the build job pushed.")
        deploying = [step for step in steps if deploys(step)]
        if not deploying or not all(uses_digest(step) for step in deploying):
            problems.append(f"{name} does not deploy needs.build.outputs.digest.")
        texts = [str(step.get("run", "")) for step in deploying] + [
            str(value) for step in deploying for key in ("with", "env") for value in (step.get(key) or {}).values()
        ]
        tagged = [image for text in texts for image in IMAGE_TAG.findall(text)]
        for image in dict.fromkeys(tagged):
            problems.append(f"{name} deploys {image}, a tag that can be pushed again; deploy the digest.")
        values = runs + [
            str(value) for step in steps for key in ("with", "env") for value in (step.get(key) or {}).values()
        ]
        if "build" not in upstream(workflow, name):
            problems.append(f"{name} does not wait for build.")
        elif any(BUILT_DIGEST.search(value) for value in values) and "build" not in needs(jobs[name]):
            problems.append(
                f"{name} reads needs.build.outputs.digest but does not need build directly, so the value is empty."
            )
    for name in production:
        for before in staging:
            if before not in upstream(workflow, name):
                problems.append(f"{name} does not wait for {before}, so production can run an image staging never ran.")
    return problems


def promotion_refusal(deploys: list[Deploy], digest: str) -> str | None:
    """Why production may not run `digest` yet, or None when it may.

    Production runs only an image that staging ran and checked: the deploy record must hold a deploy of `digest` to
    "staging" with status "succeeded". Otherwise: "<digest> has not deployed successfully to staging; deploy it there
    first." A failed staging deploy of the same digest does not count, whenever it happened.
    """
    for deploy in deploys:
        if deploy.environment == "staging" and deploy.digest == digest and deploy.status == "succeeded":
            return None
    return f"{digest} has not deployed successfully to staging; deploy it there first."


def show(deploys: list[Deploy], at: datetime) -> str:
    """One line per environment: what it ran last before `at`, by commit and digest."""
    lines = []
    for environment in ("staging", "production"):
        done = [deploy for deploy in deploys if deploy.environment == environment and deploy.at <= at]
        last = max(done, key=lambda deploy: deploy.at, default=None)
        lines.append(
            f"{environment}: nothing yet"
            if last is None
            else f"{environment}: commit {last.commit[:12]}, {last.digest[:19]}…, {last.status}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    for file in ("environments-pilot.json", "environments.json"):
        print(f"{file}:")
        for line in environment_problems(load(file)) or ["No problems found."]:
            print(" ", line)
    for file in ("deploy-pilot.yml", "deploy.yml"):
        print(f"{file}:")
        for line in promotion_problems(load(file)) or ["No problems found."]:
            print(" ", line)
    record = deploy_record("deploys.json")
    print(show(record, max(deploy.at for deploy in record)))
    for deploy in record[-2:]:
        print(f"Promote {deploy.digest[:19]}…?", promotion_refusal(record, deploy.digest) or "yes")
