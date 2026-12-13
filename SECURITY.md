# Security policy

## Supported versions

Horkos has no release yet. Until 0.1.0 is released, only the latest commit on `main` receives security fixes. From 0.1.0 on, only the latest minor release receives them.

| Version | Supported |
| --- | --- |
| Latest commit on `main`, until 0.1.0 | Yes |
| Latest minor release, from 0.1.0 | Yes |
| Any older release or commit | No |

## Reporting a vulnerability

Do not report security issues in public issues, Discussions or pull requests.

Report them only through GitHub private vulnerability reporting:

<https://github.com/horkoshq/horkos/security/advisories/new>

The report stays private between you and the maintainers. GitHub explains how this works in [Privately reporting a security vulnerability](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability).

## What to include in a report

- The affected component, and the commit SHA or version you tested.
- What the issue is and what an attacker could do with it.
- Steps to reproduce it, with a proof of concept if you have one.
- Your setup: operating system, the agent engine you used, and how Horkos was started, including the address it was bound to.
- Any workaround or fix you know of.
- Whether you want to be credited, and under what name.

## What happens next

Horkos has one maintainer, so these are aims, not guarantees:

1. **Acknowledgement** within 5 business days.
2. **Assessment** within 14 days of the report: whether we confirm the issue, how severe it is, and what we plan to do.
3. **Fix and disclosure.** We develop the fix in private and agree a disclosure date with you. We then release the fix and publish a GitHub Security Advisory, normally within 90 days of the report. We credit you in the advisory if you want to be credited.

We will keep you informed along the way. Please keep the issue private until the advisory is published. If a fix needs more than 90 days, we will tell you why and agree a new date with you.

## Scope

Reports about any part of Horkos are welcome. These areas matter most:

- **The agent command guard:** a way for an agent to run a command the guard should block, or for a review agent to change shared state.
- **Credential handling for runbooks:** secrets that leak into logs, transcripts, stored records or an agent's context.
- **The local terminal endpoint:** access by another local user, a website or another process that should not have it.
- **The server's origin and bind checks:** cross-origin requests, DNS rebinding, or the server listening on an address it should not.
- **Fingerprint and report parsing:** crafted input that crashes the parser, forges a review result, or gives two different changes the same fingerprint.

## Out of scope

- Issues that need an already compromised machine or account, such as existing root access or malware on the operator's machine.
- Findings in dependencies that have no path to exploitation in Horkos. Please report those to the dependency's maintainers. If a dependency issue is exploitable through Horkos, it is in scope.
- Social engineering of maintainers, contributors or users.

## Safe harbour

We will not take legal action against you or report you to law enforcement for security research done in good faith under this policy. Good faith means that you:

- Test only against your own installation of Horkos.
- Do not access, change or delete data that is not yours.
- Do not disrupt services or systems that other people rely on.
- Report through the channel above and give us reasonable time to fix the issue before you disclose it.

If you are not sure whether your research fits this policy, ask in a private report first.

## A note on what Horkos does

Horkos runs coding agents that have a shell on the operator's machine. An agent can do what the operator's user account can do. The agent command guard reduces the risk that an agent changes what it should not, but it is not a sandbox. Run Horkos only on a machine and account you are willing to let agents use. The threat model will be published in the project documentation.

The room server (`horkos serve`) listens on this machine only, on a loopback address or an owner-only Unix socket, and refuses requests whose host or origin it doesn't know. To reach it from elsewhere, put it behind a proxy that authenticates. [ADR-0007](docs/adr/0007-room-server-security-model.md) sets out the model.

Every call to the room server also carries its access token, new at each start and readable by you alone, or a browser session made from it with `horkos open`. There are no cookies and no setting to turn it off. [ADR-0009](docs/adr/0009-local-access-token.md) says what this protects against and what it doesn't: a program running as your own user can read the token.

API keys and tokens live in the OS keychain, through an allowlist of secure backends with no plaintext fallback, or in `HORKOS_SECRET_` variables and owner-only files; no command prints one, and no process Horkos starts inherits one. [ADR-0008](docs/adr/0008-secrets.md) says what this protects against and what it doesn't.

Automated scanning: gitleaks (secrets), CodeQL (code), dependency review, pip-audit and pnpm audit (vulnerable dependencies) and a dependency licence check run on every pull request, on `main` and weekly; OpenSSF Scorecard runs on `main`; Dependabot proposes updates weekly. See "Security checks" in [CONTRIBUTING.md](CONTRIBUTING.md).

For how Horkos handles your data, see [PRIVACY.md](PRIVACY.md).
