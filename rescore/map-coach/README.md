# Verification and experiment results

## Fresh builds on Shreya’s Run 5.3

All six builds started from an empty app on the official Milestone 3 harness. The controls used Shreya’s 64 Run 5.3 spec files. The corrected setup kept the same base and added the map, coach and a separate guide, with a one-line pointer at the end of her README. The effective spec and staged runtime were checked for every trial. The official model, launcher, time limit and spending limit were the same in all conditions.

| Configuration | Repeat | A /76 | B /66 | C /56 | D /21 | E /53 | Total /272 | Estimated cost | Agent exit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Shreya 5.3 | 1 | 76 | 66 | 56 | 21 | 52 | [271](control-1-rules.log) | $2.3273 | Submitted |
| Shreya 5.3 | 2 | 76 | 66 | 56 | 21 | 50 | [269](control-2-rules.log) | $2.5908 | Submitted |
| 5.3 + final map and coach | 1 | 76 | 66 | 56 | 21 | 33 | [252](final-1-rules.log) | $3.0222 | LimitsExceeded |
| 5.3 + final map and coach | 2 | 76 | 66 | 56 | 21 | 53 | [272](final-2-rules.log) | $2.0348 | Submitted |

The control averaged 270/272 and the corrected tools averaged 262/272 (-8 checks). Mean estimated generation costs were $2.46 and $2.53, respectively. Each mean uses two trials. The merged setup with context compression requires a separate test. These local checks do not determine the course’s hidden grade.

The five columns cover roles/invitations, channels/history, features built on messages, cluster behavior and IRC/UI. Shreya’s original scoring script ran sequentially against clean copies of the archived apps, on the idle VM. All 24 step scripts were invoked. The denominator is 272 expected rules. Each row links to the full scoring log.

## Use of the final tools

| Repeat | Model-issued map calls | Model-issued coach checks | Automatic reviews |
| ---: | ---: | ---: | --- |
| 1 | 1 | 0 | None |
| 2 | 1 | 1 | 10/10 (released) |

A model-issued check means an actual shell invocation by the agent. A submission review is a separate automatic probe. A spending-limit exit can occur without a submission request. The [run index](fresh-runs.json) records action ordinals, source hashes, release decisions and the scores of the fresh apps. Rule-check totals and the coach’s ten live checks have different denominators.

Both corrected agents invoked the map at action 13. The first app reached the staff spending cap after 173 calls and never requested submission. It had no automatic review or completed in-run ten-workflow check. The second used the probe at action 115 and passed 10/10. Its submission request at action 117 triggered a second, automatic 10/10 review and was released. Neither corrected trial demonstrated a repair caused by deferring submission. The staff cap is checked before calls, so the last billed response can push a run’s reported estimate slightly above $3.

Both corrected builds passed all 219 rules in A through D. The first passed 33/53 IRC/UI rules, and the second passed 53/53. The final trajectory audit covered all 290 recorded actions. Both agents saw the check-source rule and none of their recorded outputs showed protected checker source. There were no guard rejections in these two runs. The added safeguard was exercised by regression tests and by replaying the pilot commands.

On separate fresh app copies, after verifying all three node IDs and health, the [first corrected app](final-1-probe.log) passed 9/10 on the coach with the browser journey still failing. The [second](final-2-probe.log) passed 10/10. These are post-run diagnostics. An earlier probe on the first app started after only node 0 was healthy and returned 5/10 during startup. Both corrected apps were rerun with the same three-node readiness condition.

## Why the pilot is reported separately

| Configuration | Repeat | A /76 | B /66 | C /56 | D /21 | E /53 | Total /272 | Estimated cost | Agent exit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Superseded pilot | 1 | 76 | 66 | 56 | 21 | 52 | [271](brian-1-rules.log) | $2.6664 | Submitted |
| Superseded pilot | 2 | 76 | 66 | 56 | 21 | 42 | [261](brian-2-rules.log) | $3.0299 | LimitsExceeded |

In the pilots the long guide increased Shreya’s README from 9,903 to 11,115 characters. The full tool stdout contained her direction to use check output and keep check source closed, but the text shown to both agents omitted it. Both pilots displayed protected checker code. The controls received the warning. The pilot numbers above are retained as diagnostics and excluded from the main comparison. [Pilot trajectory audit](pilot-check-source-audit.json)

The corrected README is 9,969 characters, including the guide pointer and the check-source warning. The agent also receives a short startup reminder. A hook recognizes common direct shell reads and broad recursive searches of check implementations while allowing normal check execution and output filtering. Replaying the four original command streams through this safeguard identified 9 and 12 pilot actions and zero control actions. [README rendering check](readme-render-test.json) · [Final trajectory audit](final-check-source-audit.json)

## Checks on Shreya’s archived apps

| Run 5.3 app | REST routes directly recognized | REST routes marked probable | Initial UI hooks | Data-dependent UI hooks | Live coach |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Repeat 1](historical-map-r1.txt) | 42/45 | 3 | 52/52 | 7/14 | [9/10](historical-probe-r1.log) |
| [Repeat 2](historical-map-r2.txt) | 43/45 | 2 | 52/52 | 13/14 | [10/10](historical-probe-r2.log) |

Both maps also recognized the browser entry route. The first app failed the real browser journey that opens a seeded thread reply. Shreya’s original repeat-1 scoring log also reports a missing thread-opening control. Both apps passed the stronger Redis version and publish/subscribe check. The earlier map directly recognized 10/45 and 0/45 REST routes on the same two archived apps. Source evidence alone does not establish behavior.

An idle-machine calibration reproduced Shreya’s historical 272/272 score for the second archived app. A preliminary calibration run during the builds scored 265/272 and recorded seven rules that its internal time allowance did not reach. The fresh comparisons above were performed serially after generation. Timings can still vary.

## Reproduction and scope

Shreya’s public source commit is `527e49c8a5ea57c7f9a044b04a58d5c3c90f580e` and the staff M3 base is `671fdec53275e8e13273c7bc71e19b8ec1f7c8da`. The model settings, course launcher, budget and generated app contents were preserved. Reinstalling the delivery from a fresh staff checkout reproduced all 69 corrected spec files and the agent source bytes. The project includes 12 offline tests covering the map, probe, both course agent classes, disabled control, file preservation, conflicting hooks and a neighboring simulated compression edit.

A separate local archive, `brian-map-coach-run-evidence.zip`, preserves the six complete job folders, their generated apps, transcripts, input files and the original scoring driver. The regular empty-spec baseline and single-improvement arms for the final team assignment should correspond to the version the team actually submits.

The two bundle commit IDs in the run index identify local revisions of the original installer package. The recorded runtime and spec hashes identify the code used in the trials. This fork installs the corrected versions directly.
