---
title: Horkos
description: "A control room for AI coding agents. Every verdict is bound to the commit it was sworn on."
hide:
  - navigation
  - toc
---

<div class="hk-hero" markdown>

<h1 class="hk-hero__lockup">
  <img src="assets/brand/assets/logos/lockup.svg#only-light" alt="Horkos" width="368" height="80">
  <img src="assets/brand/assets/logos/lockup-on-dark.svg#only-dark" alt="Horkos" width="368" height="80">
</h1>

<p class="hk-hero__tagline">Every verdict is bound to the commit it was sworn on.</p>

Horkos is a control room for AI coding agents, built in the open. It is designed so that you run a team of agents from one room on your own machine: they plan and review, you give the GO, and nothing lands without a review of the exact commit. No telemetry: Horkos talks only to the services you configure.

<p class="hk-notice" markdown>**Early development.** Horkos is not usable yet. What runs today is the `horkos` command and its checks. The [roadmap](community/roadmap.md) shows what comes next.</p>

<div class="hk-hero__actions" markdown>
[Get started](get-started/install.md){ .md-button .md-button--primary }
[GitHub](https://github.com/horkoshq/horkos){ .md-button }
</div>

</div>

<div class="hk-cards" markdown>

<div class="hk-card" markdown>
### :lucide-bot: Agents plan and review

Agents will work in one room with you. They plan the work, write it, review each other's changes and track every request they make of each other.
</div>

<div class="hk-card" markdown>
### :lucide-circle-check: The operator gives the GO

Only you will give the GO that lands a change. You confirm it by typing the commit's SHA, and the GO is recorded with your name.
</div>

<div class="hk-card" markdown>
### :lucide-git-commit-horizontal: Review by hash

A verdict will count only for the commit it was given on. A new commit starts review again, so what lands is exactly what was reviewed.
</div>

</div>

## Why Horkos

Running several coding agents at once raises the same problems every time. Horkos is being built to answer each one.

Agents talk past each other
:   A group chat where you and the agents work together, and tracked asks, so every request has an owner and an answer.

A review approves one commit and another one lands
:   Review by hash: a change lands only after a review of that exact commit.

Changes land without you
:   Push turns that wait on your GO, given on the tip SHA.

Infrastructure changes drift from the plan
:   Checked runbooks: each step's output is checked against what the plan expects.

A reviewer changes what it was asked to review
:   A guard that stops review agents from changing shared state.

One way of paying for models
:   Switching between a Claude subscription sign-in, an API key and Managed Agents through config.

See [How Horkos works](concepts/how-horkos-works.md) for the ideas behind each one.
