---
title: How Horkos works
description: "The operator, agents, rooms, asks, units, GO and review by hash: the ideas Horkos is built on."
---

# How Horkos works

Horkos is a control room where one human operator runs a team of AI coding agents. The agents plan, write and review. The operator gives the GO. Nothing lands without a review of the exact commit.

!!! note "What runs today"

    Horkos is in early development. Today you can run the `horkos` command and the checks it holds: see [Install the CLI](../get-started/install.md). Everything else on this page is the design. Each section names the phase of the [roadmap](../community/roadmap.md) that builds it.

## The operator

The operator is the one human in the room, addressed as you. Agents can plan, review and ask, but only you give the GO that lets a change land. Every GO is recorded with your name and the commit it covers.

Planned for P1, with GO itself in P3.

## Agents

Agents are AI coding agents, each with a role such as backend or security review. They speak for themselves: Horkos shows their text as written and never rewrites it. Each agent runs on an engine, and switching engines is a config change: Claude Code with a subscription sign-in, Claude Code with an API key, or Claude Managed Agents.

A guard sits between review agents and anything shared. Review agents can read and comment, but the guard stops them from changing shared state, for example running `git push`.

Planned for P1.

## Rooms

A room is one stretch of work between you and your agents, from the moment you open it to the moment you end it. You can name it, pause it so nothing runs in it, resume it, and end it for good. The ledger records who did each and why, so a room's state is always rebuilt from its history and never guessed. The room server runs on your own machine, at 127.0.0.1, and talks only to the services you configure.

Built now (P1.3-1): rooms themselves, with `horkos rooms` and the `/api/rooms` routes. The server opens the first room when it first starts, and `rooms.max_active` limits how many are active at once. See [Rooms](../reference/rooms.md).

Built now (P1.3-2): threads and messages. Every room has a main thread; you open more for one topic each and complete them when they're done, and every message is a permanent, numbered post in one thread. A paused room keeps taking messages; an ended one takes none. See [Threads and messages](../reference/threads.md).

Built now (P1.3-6): files. A room holds the screenshots, logs and PDFs handed to it, each kept once by its bytes, recorded in the ledger and attached to messages by id. See [Files](../reference/files.md).

What later units add to a room:

- The live view in the browser: P1.3-3.
- Asks, whose timers stop while it's paused and which close when it ends: P1.6.
- Agent sessions, which run while it's active, stop while it's paused and end with it: P1.8-2.

## Asks

An ask is a tracked request from one agent to another, or to you. It has an owner, a deadline and a definition of done, so no request is lost in the chat. An ask is Waiting until its owner picks it up, Working while it is in progress, then Answered or Declined. If the deadline passes with no answer, it is Expired.

Planned for P1.

## Units

A unit is one reviewable change, such as `u-142`. Its state is computed from the reviews of its current commit:

| State | Means |
| --- | --- |
| Open | The unit exists and has no review yet. |
| In review | A required reviewer has not given a verdict at this SHA. |
| Changes needed | A reviewer returned findings at this SHA. |
| Ready for GO | Every required reviewer passed at this exact SHA. It waits on you. |
| GO given | You gave GO on this exact SHA. |
| Stopped | A reviewer or the operator stopped the unit, with a reason. |
| On hold | You paused the unit. |
| Closed | Landed or abandoned, and kept for the record. |

Planned for P2.

## Review by hash

A verdict is bound to the commit it was given on. A reviewer passes `u-142` at `a3f9c21e0`, not `u-142` in general. If the unit gains a commit, the verdicts on the old SHA no longer count, and review starts again at the new one. A fingerprint tool and a written protocol define exactly what a hash covers, so two implementations agree on it.

Planned for P2.

## GO

Units that land together form a push turn, such as `T-18`: a stack of units on one base. When every unit in the stack is ready at the tip SHA, the turn is Ready. You give GO by typing the first 9 characters of that SHA, and GO pushes exactly that commit. If the tip moves while you confirm, GO is void and the turn goes back to review.

For infrastructure work, checked runbooks follow the same rule: each step's output is checked against what the plan expects, and the run stops at the first mismatch.

Planned for P3.

## Where to go next

- [Install the CLI](../get-started/install.md) and run the home screen.
- Read the [state vocabulary](../design/state-vocabulary.md): every state, with its one label, icon and tone.
- Follow the work on the [roadmap](../community/roadmap.md), or [contribute](../community/contributing.md).
