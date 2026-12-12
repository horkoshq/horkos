# Repository settings

The ruleset that protects `main` and the repository's settings live in `.github/repo-settings/`, so a change to them is reviewed like any other change:

- `ruleset-main.json` is the `main` ruleset: no deletion or force push, linear history, signed commits, pull requests merged by squash only, the required status checks and the code scanning results.
- `pages.json` holds the GitHub Pages settings: the site is built by a workflow (`build_type`), the Docs workflow, with no custom domain and HTTPS enforced.
- `repository.json` holds the merge settings (merge methods, the squash commit title and message, auto-merge, update branch, delete branch on merge), the features (issues, Discussions, wiki and projects), the default branch, and the security settings (secret scanning, push protection, vulnerability alerts, Dependabot security updates and private vulnerability reporting).

`scripts/repo_settings.py` reads and changes them with the GitHub CLI, signed in as an account with admin rights on the repository. They need the network and those rights, so `just check` leaves these recipes out:

- `just repo-settings-check` prints each difference between the live repository and the files, as a path, the live value and the file value, and fails on any drift.
- `just repo-settings-export` writes the live settings into the files in a stable form: no ids, timestamps or links, keys and lists sorted.
- `just repo-settings-guard` checks that every required status check ran on the head commit of the most recently merged pull request.
- `just repo-settings-apply` shows the differences and the API calls that fix them, runs the guard, and asks you to type `y` in a terminal. Then it changes only what differs, so running it again changes nothing.

**To change a setting**, change the file in a pull request. After it merges, a maintainer runs `just repo-settings-apply`, then `just repo-settings-check`, which should report no drift. A setting changed only on GitHub shows up as drift, and the next apply puts the file's value back.

**Required checks.** A pull request merges into `main` only when these checks pass, each reported by the GitHub Actions app (`integration_id` 15368): **CI passed**, **Security passed**, **Docs**, **Line limit (500 lines)**, **Design files**, **Generated files**, **DCO sign-off** and **PR title**. The branch must also be up to date with `main` (`strict_required_status_checks_policy`), so what merges is what was tested. When `main` moves on, use **Update branch** on the pull request.

The ruleset requires the aggregate checks, never a single matrix leg: **CI passed** fails unless every CI job succeeded on every platform, and **Security passed** unless every security job did. Adding a platform such as Windows, or a job, changes no rule, and no new leg can be left out by mistake. JSON has no comments, so this note stands in for one next to `required_status_checks`: add only aggregates and single-job workflows there. Scorecard and the label sync run only on `main`, so they are never required.

A required check's `context` must match the job's `name:` exactly. A name that never runs would block every merge, so `just repo-settings-apply` refuses any required check that did not run, as a completed check run from the named app, on the last merged pull request. To rename a required job, remove the old name from the ruleset and apply, merge the rename, then add the new name and apply again.

**CodeQL merge protection.** The `code_scanning` rule requires results from CodeQL. A pull request cannot merge while those results hold an alert at or above the thresholds: an alert of level error (`alerts_threshold`: `errors`), or a security alert of high or critical severity (`security_alerts_threshold`: `high_or_higher`). The **Analyze (...)** jobs that produce the results are covered by this rule rather than required by name.

**What you see on a pull request.** In the checks list, each of the eight checks above carries the **Required** label. The merge button stays disabled until every required check passes and the code scanning rule is met. The other checks, such as each platform's CI job, show without the label: **CI passed** stands for them.
