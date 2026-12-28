# Secret scanning in CI

## Concept

Steps 3.1 to 3.3 keep the service's secrets out of its environment, its caches and its logs. One way in is left: a person commits one. Step 0.2 found four secrets the pilot's repository had already shared, by scanning its files once, by hand. The firm needs that scan on every change, before it is merged, and it needs it on every commit of the change: the pilot's last leak was a `.env` file added in one commit and deleted in the next, so the pull request's final files were clean while its history still held the password. This step runs step 0.2's scan over every commit of a pull request, with an allow-list for the invented values tests need.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027).

## Theory

**A removed secret is still shared.** A commit that deletes a secret leaves it in the commit before, and every clone of the repository, and every fork, holds that commit. So "the latest files are clean" proves nothing: the scan reads each commit the pull request adds, and a secret found in any of them is treated as shared, which means changing it at the service that issued it, as step 0.2's review says. Rewriting history afterwards does not bring it back from the clones that already have it.

**Which commits.** A pull request's own commits are those reachable from its head and not from its base: `git rev-list base..head` lists them, and `--reverse` gives them oldest first ([git rev-list](https://git-scm.com/docs/git-rev-list.html)). `actions/checkout` fetches only one commit by default; `fetch-depth: 0` fetches all history for all branches and tags, so every commit is there to read ([actions/checkout](https://github.com/actions/checkout)). `secret-scan.yml` is the job: it passes the base and head SHAs through environment variables (step 2.4), writes the list to `commits.txt` and scans each commit's added and changed files. `commits_in` reads that list and refuses any line that is not a full SHA, so a git error message is never read as "no commits".

**Each finding once, by fingerprint.** A secret added in one commit is still in the next commit's file, so scanning each commit's whole files would report it again and again. A **fingerprint** names a finding without writing its secret down: the SHA-256 hash of its rule, its path and the text of its line (SHA-256 turns any text into 64 hexadecimal characters, and the text cannot be read back from them). It is not a safe for the secret, though: the hash has no salt, so anyone who can guess candidate lines can hash each and compare, and a short or common value can be found that way. Keep the allow-list for invented test values, where nothing is lost if one is. The same line in a later commit, even moved to another line number, has the same fingerprint and is reported once, by the first commit that brought it in; a changed value has a new one.

**An allow-list, reviewed.** Tests sometimes need a value that looks like a secret: an invented key that the settings tests read. Each such value goes on an allow-list by its fingerprint and its path, never by its value, with the person who agreed it and why, and only in a test folder (`tests/` or `fixtures/`). An entry with no owner, no reason or a path outside the test folders covers nothing, so a real secret cannot be waved through by adding a line to the list. The allow-list belongs under code owners, as [course 5's step 3.4](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/course/exercises/36/README.md) protects its gate's files.

**Before the commit, and again in CI.** A git **pre-commit hook** runs before each commit, and a non-zero exit stops the commit ([githooks](https://git-scm.com/docs/githooks)): `pre-commit`, beside this file, shows the firm's hook: it runs `scan_staged.py`, a short script (not part of this step) that passes each staged file to `find_secrets`, so most mistakes never become a commit at all. Hooks live outside the tracked files, so the firm keeps it in `.githooks/` and each engineer turns it on once with `git config core.hooksPath .githooks`. `git commit --no-verify` skips the hook, and not every engineer turns it on, so the CI job scans every commit again: the hook is the fast warning, the job is the check that cannot be skipped. The job itself runs from code the pull request can change; [course 5's step 3.4](https://github.com/IcodeNet/icode-course-fde-evals/blob/main/course/exercises/36/README.md) shows how to run such a check from the base branch so that a pull request cannot edit the check that judges it. Two more limits: a force-push that rewrites the pull request's branch takes the bad commit out of `base..head`, so the check can turn green although the secret was pushed and may already be in someone's clone; and a scan in CI runs only after the push. GitHub's own push protection blocks pushes that contain secrets before they reach the repository, with patterns and detection of its own; on a repository it needs GitHub Secret Protection to be turned on ([about push protection](https://docs.github.com/en/code-security/concepts/secret-security/about-push-protection)).

## Check questions

```question
id: last-commit-only
prompt: A pull request adds .env with a password in its second commit and deletes it in its third. A scan of the head's files finds nothing. Why does the check still fail it?
options:
  - It should not; the files are clean
  - Because the second commit is part of the repository's history in every clone, so the password is shared and must be changed
  - Because .env files are not allowed in pull requests
answer: Because the second commit is part of the repository's history in every clone, so the password is shared and must be changed
explanation: >-
  Deleting the file in a later commit does not take the password back. The scan reads every commit the pull request
  adds.
```

```question
id: fingerprint
prompt: Why does the allow-list name a test value by its fingerprint and path, not by its value?
options:
  - Because values are too long
  - Because the allow-list is itself a committed file, and a value written in it would be one more copy of it; a fingerprint names the finding without writing the value down
  - Because fingerprints are faster to compare
answer: Because the allow-list is itself a committed file, and a value written in it would be one more copy of it; a fingerprint names the finding without writing the value down
explanation: >-
  Even an invented value is better kept out of one more file, and the rule is the same for every finding.
```

```question
id: hook-and-ci
prompt: The firm has a pre-commit hook that runs the scan. Why does it also run the scan in CI?
options:
  - Because hooks are slow
  - Because git commit --no-verify skips the hook, and an engineer may never have turned it on, so only the CI job checks every commit of every pull request
  - Because CI has more secrets to find
answer: Because git commit --no-verify skips the hook, and an engineer may never have turned it on, so only the CI job checks every commit of every pull request
explanation: >-
  The hook warns early; the job is the check nobody can skip.
```

```question
id: allow-anywhere
prompt: In your own words, why may an allow-list entry name only a file under tests/ or fixtures/?
answer: >-
  An allowed value is meant to be an invented one that a test needs. A file elsewhere is code or configuration the
  service runs with, so a secret-looking value there is most likely real, and allowing it would let a real secret
  through by adding one line to a list.
explanation: >-
  The allow-list is for test data, and its owner and reason say who agreed it.
```

## Hands-on

`scan.py` is step 0.2's solution, unchanged (a repository test keeps the two equal). `main.py` gives you `Commit`, `Hit`, `Allowed`, `load` and `fingerprint`; `pull-request.json` is a recorded pull request of three commits, `allowlist.json` the firm's allow-list, and `secret-scan.yml` and `pre-commit` the job and the hook, to read. Write four functions, and read `test_main.py` first:

- `commits_in(rev_list)` reads what `git rev-list --reverse` printed.
- `scan_commits(commits)` scans every commit, each finding once.
- `allowlist_problems(allowlist)` names entries with no owner, no reason, or a path outside the test folders.
- `gate(hits, allowlist)` gives the lines that fail the check.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/36`): every commit together fails on the second commit's three findings, and a scan of the last commit alone wrongly finds nothing.

## Recap and next

Every commit of every pull request is now scanned, each finding reported once by a fingerprint that does not write the secret down, with an allow-list that only reviewed test values can use, and a hook that warns before the commit. **Next:** the Module 3 recap.
