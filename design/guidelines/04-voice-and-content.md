# Voice and content

Horkos talks like a careful colleague on an operations shift: plain, exact, brief, and never excited.

## Rules

- Short sentences. One idea each. Lead with the fact.
- Name states exactly as the vocabulary does: Ready for GO, GO given, Changes needed, Stopped, On hold. Never synonyms (Approved, Shipped, Blocked for a unit, Done for a push).
- Sentence case for everything. Keep GO, SHA, ID, YAML and product names as written.
- Buttons are verbs with their object when it matters: `Stop u-142`, `Give GO…`, `Hold`, `Use for this run`. An ellipsis means a dialog follows.
- Views and panels are nouns: Queue, Reviewers, Fingerprints.
- Errors say what happened, then what to do: `Can't reach the room server. Start it with horkos serve, then retry.`
- Numbers carry units and stay exact: `2 to add, 1 to change, 1 to destroy`, `$186.42`, `12 min`.
- SHAs show 9 characters. Unit ids, turn ids and runbook ids are shown as written (`u-142`, `T-18`, `RB-4`).
- Agents' text is shown as written. The UI never rewrites, summarises or decorates it.
- No hype, no jokes, no exclamation marks, no emoji, no em dashes. Use a full stop, a colon or a comma.
- Address the operator as you; the system speaks without I. Agents speak for themselves.
- Times are local, 24-hour (`11:46`); ages are relative (`4 min`, `1 h`); dates are `11 Dec 2026`.

## Riskiest moments

| Moment | Copy |
| --- | --- |
| Give GO button | `Give GO…` (enabled only at Ready). Help: `GO applies to the tip SHA only. You will type its 9 characters to confirm.` Disabled help: `GO is available when every unit in the stack is ready at the tip SHA.` |
| GO dialog | Title `Give GO on push turn T-18`. Body `GO pushes exactly this commit. If the tip changes after you confirm, GO is void and the turn goes back to review.` Field `Type a3f9c21e0 to confirm`. Confirm `GO a3f9c21e0`. Footer `GO is recorded as Dana Ortiz.` |
| GO recorded | Toast `GO recorded for T-18. Pushing a3f9c21e0 to main.` |
| Tip moved during GO | Banner (danger) `GO was not given. The tip of T-18 moved to f01c8e2d7 while the dialog was open. Review starts again at the new SHA.` |
| Stop a unit | Title `Stop u-142?` Body `Stopping voids every verdict and tells the owner. It can be reopened later.` Buttons `Keep running`, `Stop u-142`. |
| Unit stopped (notice) | `u-139 stopped by backend. The migration drops orders.legacy_ref, still read by the worker.` |
| Hold | Button `Hold`. Record `T-18 held by Dana Ortiz at 12:10.` Resume button `Resume`. |
| Loosen a guard rule | Title `Loosen guard rule`. Callout `This loosens a guard rule. Review agents will be able to run git push. Every agent sees this change in the room.` Field `Type the rule name deny-git-push-reviewers`. Reason `Reason, for the ledger`. Confirm `Loosen rule`. Room notice `Dana Ortiz loosened deny-git-push-reviewers until 18:00: hotfix for the release branch.` |
| Force override | Title `Override the review rule for u-142`. Callout `This counts u-142 as reviewed by security without a verdict. The override is recorded with your name and reason.` Confirm `Override`. |
| Credentials | Title `Enter credentials for step 4`. Facts `Held in memory for 15 minutes, then wiped.` `Never written to disk, the ledger, the log or any agent's context.` `Only step 4 can read it.` Confirm `Use for this run`. |
| Runbook mismatch | `Output did not match at step 3. Nothing after step 3 has run. Fix the plan or update the expected output, then paste again.` Reason `Stopped at step 3. The plan changes 1 and destroys 1 resource; the runbook expects 0 and 0.` |
| Settings save | Header `Review changes to horkos.yaml`. Badge `Applies live` or `Needs a restart`. Footer `Logged to the ledger as a config change by you.` Error `review.rules[2].paths must be a list of globs, got a string.` |

## Empty states

- Inbox: `Nothing is waiting on you.`
- Push turns: `No push turns yet. The coordinator places a turn when units are ready to push together.`
- Queue column: `No units queued for backend.`
- Search: `No command or item matches "rate".`

## Errors

- Unreachable server: `Can't reach the room server` · `Nothing is listening on 127.0.0.1:8787.` · `Start it with horkos serve, then retry.`
- Engine signed out: `Engine signed out. Agents are paused until you sign in again.`
- Invalid config at start: `horkos.yaml has 2 errors. The room did not start.` followed by each path and message, then `Fix them and run horkos serve again, or run horkos config validate.`
- Forbidden (remote access): `This token can't give GO. Ask an operator listed under operators in horkos.yaml.`
