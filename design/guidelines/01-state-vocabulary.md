# State vocabulary

Every state has one semantic token, one icon, one label, one tone and one style. Components read them from `export/states.json`; nothing else may name a state. The label is always shown, so no state depends on colour.

## Styles

| Style | Looks like | Means |
| --- | --- | --- |
| solid | Filled with `<tone>-fill`, text `on-<tone>` | Solid fill, on-tone text. A committed fact from the ledger that the operator must not miss: GO given, GO, stopped, urgent. |
| outline | Surface ground, 1.5 px dashed `<tone>-border`, text `<tone>-fg` | Surface background, 1px tone border, tone text. Reserved for states that wait on the operator's command: ready for GO and ready. |
| subtle | `<tone>-bg-subtle` ground, text `<tone>-fg` | Tinted background, tone text. Work in flight or a settled result that needs no action. |
| quiet | No ground or border, `text-tertiary`, icon kept | No background or border, tertiary text, icon kept. Finished or abandoned items that stay for the record. |

## The two states that must never be confused

**Ready for GO** is outline, dashed, target icon (`circle-dot`), ready tone (magenta), and the word Ready. **GO given** is solid, check icon (`circle-check`), go tone (green), the words GO given, the operator's name and the SHA. They differ in style, icon, word, tone and fill at once. Solid is reserved for committed facts; dashed outline is reserved for waiting on the operator.

The tones follow a flight-deck convention: magenta for a commanded target not yet engaged, green for engaged, amber for caution, red for warning.

## Unit states

| State | Token | Icon | Tone | Style | Usage rule |
| --- | --- | --- | --- | --- | --- |
| Open | `state-unit-open` | `circle` | neutral | subtle | Unit exists and has no review yet. |
| In review | `state-unit-in-review` | `eye` | info | subtle | At least one required reviewer has not given a verdict at this SHA. |
| Changes needed | `state-unit-changes-needed` | `pencil-line` | attention | subtle | A reviewer returned findings at this SHA. Show the finding count beside the pill. |
| Stopped | `state-unit-stopped` | `octagon-x` | danger | solid | A reviewer or the operator stopped the unit. Always show the reason inline. |
| Ready for GO | `state-unit-ready-for-go` | `circle-dot` | ready | outline | Every required reviewer passed at this exact SHA. Waiting on the operator. Never solid. |
| GO given | `state-unit-go-given` | `circle-check` | go | solid | The operator gave GO on this exact SHA. Always show who and the 9-character SHA. |
| On hold | `state-unit-on-hold` | `circle-pause` | neutral | subtle | The operator paused the unit. Show who held it and when. |
| Closed | `state-unit-closed` | `archive` | neutral | quiet | Landed or abandoned. Kept for the record. |

## Push turn states

| State | Token | Icon | Tone | Style | Usage rule |
| --- | --- | --- | --- | --- | --- |
| Placed | `state-turn-placed` | `layers` | neutral | subtle | The turn has a stack of units on one base and no review yet. |
| In review | `state-turn-in-review` | `eye` | info | subtle | Reviews of the tip SHA are still open. |
| Changes | `state-turn-changes` | `pencil-line` | attention | subtle | A unit in the stack needs changes. |
| Stopped | `state-turn-stopped` | `octagon-x` | danger | solid | The turn is stopped. Show the reason and who stopped it. |
| Ready | `state-turn-ready` | `circle-dot` | ready | outline | The tip SHA is fully reviewed. Waiting on the operator's GO. |
| GO | `state-turn-go` | `circle-check` | go | solid | GO given on the tip SHA. The turn is frozen. Show who and the SHA. |
| Hold | `state-turn-hold` | `circle-pause` | neutral | subtle | The operator paused the turn. |
| Pushed | `state-turn-pushed` | `arrow-up-to-line` | go | subtle | The push landed. Show the remote ref and the SHA. |
| Closed | `state-turn-closed` | `archive` | neutral | quiet | Closed from the remote after the push. |
| Dropped | `state-turn-dropped` | `circle-slash` | neutral | quiet | Abandoned before a push. Show the reason. |

## Runbook states

| State | Token | Icon | Tone | Style | Usage rule |
| --- | --- | --- | --- | --- | --- |
| Draft | `state-runbook-draft` | `file-text` | neutral | subtle | Steps are being written. |
| Checking | `state-runbook-checking` | `list-checks` | info | subtle | Pasted output is being checked against the expected output. |
| Blocked | `state-runbook-blocked` | `triangle-alert` | attention | subtle | A precondition is missing. Say which one. |
| Ready | `state-runbook-ready` | `circle-dot` | ready | outline | Checks passed. Waiting on the operator to start. |
| Running | `state-runbook-running` | `circle-play` | info | subtle | A step is running. Show which step. |
| Stopped | `state-runbook-stopped` | `octagon-x` | danger | solid | Output did not match at a step. The run stops there. Show the step and the mismatch. |
| Done | `state-runbook-done` | `circle-check` | go | subtle | Every step matched its expected output. |
| Closed | `state-runbook-closed` | `archive` | neutral | quiet | Kept for the record. |
| Dropped | `state-runbook-dropped` | `circle-slash` | neutral | quiet | Abandoned. Show the reason. |

## Ask states

| State | Token | Icon | Tone | Style | Usage rule |
| --- | --- | --- | --- | --- | --- |
| Waiting | `state-ask-waiting` | `clock` | neutral | subtle | Delivered, no reply yet. Show the deadline. |
| Working | `state-ask-working` | `circle-ellipsis` | info | subtle | The recipient accepted it and is working on it. |
| Answered | `state-ask-answered` | `message-circle-reply` | go | subtle | Answered against its definition of done. |
| Declined | `state-ask-declined` | `circle-x` | neutral | subtle | The recipient declined. Show the reason. |
| Expired | `state-ask-expired` | `clock-alert` | attention | subtle | The deadline passed with no answer. Escalation applies. |
| Reassigned | `state-ask-reassigned` | `arrow-right-left` | neutral | subtle | Moved to another recipient. Show from and to. |

## Finding severities

| State | Token | Icon | Tone | Style | Usage rule |
| --- | --- | --- | --- | --- | --- |
| Urgent | `state-severity-urgent` | `chevrons-up` | danger | solid | Blocks GO. Must be fixed or waived by the operator. |
| High | `state-severity-high` | `chevron-up` | danger | subtle | Must be fixed before GO unless waived. |
| Medium | `state-severity-medium` | `equal` | attention | subtle | Should be fixed; may be deferred with the operator's approval. |
| Low | `state-severity-low` | `chevron-down` | neutral | subtle | Optional. Never blocks. |

## Verdicts

| State | Token | Icon | Tone | Style | Usage rule |
| --- | --- | --- | --- | --- | --- |
| Pass | `state-verdict-pass` | `check` | go | subtle | No findings at this SHA. Always shown with the SHA it applies to. |
| Findings | `state-verdict-findings` | `flag` | attention | subtle | One or more findings at this SHA. Show the count by severity. |

## Claim labels

| State | Token | Icon | Tone | Style | Usage rule |
| --- | --- | --- | --- | --- | --- |
| Read | `state-claim-read` | `book-open` | neutral | subtle | The agent read the source. Solid border. |
| Inferred | `state-claim-inferred` | `lightbulb` | neutral | subtle | Reasoned, not read. Dashed border. |
| Unknown | `state-claim-unknown` | `circle-help` | neutral | subtle | Not established. Dotted border. |

## Actors

| State | Token | Icon | Tone | Style | Usage rule |
| --- | --- | --- | --- | --- | --- |
| Operator | `actor-operator` | `user-round` | accent | subtle | The human who gives GO. Square monogram avatar, name in accent, tinted message band. |
| Coordinator | `actor-coordinator` | `compass` | neutral | subtle | The agent that routes work. Generated avatar plus a compass badge. |
| Agent | `actor-agent` | `bot` | neutral | subtle | Any other agent. Generated avatar and display name. |
| System | `actor-system` | `cog` | neutral | quiet | The router and the ledger. Notice rows, no avatar bubble, secondary text. |
| Builder | `actor-builder` | `hammer` | neutral | subtle | A build session on a unit. Generated avatar with a dashed frame and a hammer badge. |

## Agent avatars

Agents are told apart by a generated shape and a name, never by colour alone. Slot `i` is the agent's position in `agents[]`. Shape is `i mod 10`: disc, square, triangle, diamond, hexagon, plus, ring, bars, chevron, half-disc. Colour is `avatar-((3i mod 10) + 1)`, so ten agents get ten shapes and ten colours, and agents next to each other in config never share a hue family. Agents without a slot use FNV-1a of their id, mod 10. The operator is a square monogram; the system is a gear; the coordinator carries a compass badge; builders carry a hammer badge and a dashed frame.
