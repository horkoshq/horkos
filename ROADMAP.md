# Roadmap

Gatehouse is built in six phases. Each phase ends at a gate: a check that must pass before the next phase starts.

This is a plan, and it may change. Progress is tracked in the [milestones](https://github.com/thomasbernier97/gatehouse/milestones).

## P0: Foundation

The repository, tooling, CI, configuration, the ledger and a fake engine for tests.

**Gate:** CI is green on an empty room.

## P1: Core room, engines and governance kit

Rooms, threads, tracked asks and the queue board. Three switchable engines: Claude Code with a subscription sign-in, Claude Code with an API key, and Claude Managed Agents. The agent command guard, the Claude Code governance kit and the command-line interface.

**Gate:** an example runs on every engine, and v0.1 is published.

## P2: Review by Hash

The protocol specification, the fingerprint tool, units, review policy, verdicts and computed state.

**Gate:** the Python fingerprint tool and the reference fingerprint tool agree on every fixture.

## P3: Delivery

Push turns, the GO given against a tip SHA, and checked runbooks with a Terraform provider.

**Gate:** a unit goes from prompt to `main` on the sample repository.

## P4: Interfaces

The web UI and the desktop app.

**Gate:** the end-to-end suite is green on Linux and macOS.

## P5: Integrations, hardening and 1.0

Adapters for issue trackers and documentation tools, code search, memory and dreams, fuzzing, and the documentation.

**Gate:** a real production team runs on the published package with zero patches.
