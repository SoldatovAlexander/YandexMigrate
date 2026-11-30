# VeriLayer v0.5: Stop Gates and Evidence quick reference

Source of truth is [METHODOLOGY-v0.5.md](METHODOLOGY-v0.5.md) §§12–18. No S13 exists.

## Four independent axes

| Axis | States | Meaning |
| --- | --- | --- |
| VO | OPEN, PLANNED, SUPPORTED, VERIFIED, FAILED, WAIVED | Whether a claim is supported for specified object/scope |
| Verification run | NOT_RUN, EXECUTED_PASS, EXECUTED_FAIL, INFRA_BLOCKED, INCONCLUSIVE | What happened in an actual attempt |
| Gate | PASS, CONDITIONAL_PASS, BLOCKED, ESCALATED | Whether a **specific** dependent action can continue |
| Agent action | PROCEED, REVISE, INVESTIGATE, ESCALATE | Next agent behavior |

A VO marked WAIVED is **not** VERIFIED. A NOT_RUN/INFRA_BLOCKED test is **not** PASS or an observed failure of product behavior. A design review may support L1 but cannot verify L5. Never report dates, commands, results, approvals or evidence links that were not observed.

## Stop Gates S01–S12

| ID | Trigger | Mode | Remedy |
| --- | --- | --- | --- |
| S01 | Essential goal not testably defined | HOLD | Clarify metric/scenario; safe mock allowed |
| S02 | Incompatible binding requirements | ESCALATE | Owner records priority and resolution |
| S03 | Architecture breaches mandatory invariant/constraint | HARD | Reconsider architecture, review; TRIZ if material conflict |
| S04 | Significant claim has no oracle or method | HOLD | Define level, scope, oracle and method |
| S05 | Blocking VO unsatisfied for relevant gate | HARD | Relevant valid evidence or authorized legal exception |
| S06 | Evidence does not support claim/scope | HOLD/HARD | Scope claim narrowly or obtain suitable evidence |
| S07 | Mandatory executable verification failed | HARD | Fix and rerun; do not silence tests |
| S08 | Required verification did not happen | HOLD/HARD | Run/retry; NOT_RUN and INFRA_BLOCKED are not PASS |
| S09 | Acceptance criterion/scope changed without approval | HARD | Restore, authorize control change, re-evaluate |
| S10 | Irreversible risk or no authority | HARD/ESCALATE | Tool-level restriction and risk owner approval |
| S11 | Traceability stale after change | HOLD | Recheck affected VO, dependencies, versions and evidence |
| S12 | Mandatory integrated acceptance failed | HARD | Pass actual acceptance or authorize scope change |

HOLD/HARD/ESCALATE are the **operating modes** of listed gates, not new values of the four-state Gate axis. BLOCKED on dependent feature A never globally blocks an independent safe task B. Evaluate independence, do not merely assert it.

## Evidence provenance and oracle checks

For each proof, identify the claim/VO, artifact and exact version, origin level and target level, test/review method, source/tool/author, run source, date, input/environment, actual outcomes including negatives, reproducibility, scope limits, reviewer independence where relevant, primary source reference and residual risk. Link to real records, not illustrative placeholder URLs.

The agent's description of a run is evidence that it described it, not evidence that external systems behaved correctly. Automated metadata lint cannot authenticate CI output, approval, evidence integrity or enforce permissions. The example checker in the To-Do starter kit is explicitly educational.

## Gate decision example (not an actual completed test)

Target: release an app feature requiring crash-recovery persistence. Only a serialization unit test exists; mandatory E2E recovery is NOT_RUN. The relevant VO remains PLANNED or SUPPORTED at limited scope. S05/S08 block that release action. Independent spellchecking may continue. Gate=BLOCKED, agent action=INVESTIGATE. No part of this example establishes a live PASS.
