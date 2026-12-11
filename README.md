# Gatehouse

A control room for AI coding agents: they plan and review, you give the GO, and nothing lands without a review by hash.

**Status:** early development. Gatehouse is not usable yet. It is being built in public.

## What it will do

- A group chat where the operator and agents work together.
- Tracked asks between agents, so every request has an owner and an answer.
- Review by hash: a change lands only after a review of that exact commit.
- Push turns gated on the operator's GO.
- Checked runbooks for infrastructure work.
- A guard that stops review agents from changing shared state.
- Switching between a Claude subscription sign-in, an API key and Managed Agents through config.

## License

Gatehouse is licensed under the Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
