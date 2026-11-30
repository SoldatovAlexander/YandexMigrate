# Operational workflow — VeriLayer Method v0.5

This is a practical companion to [METHODOLOGY-v0.5.md](METHODOLOGY-v0.5.md), not an additional normative policy.

## Input packet and decision boundary

- Requested *action*, exact scope and revision; dependencies and independent tasks.
- Approved goal, source requirements, acceptance criteria and their authorized owner.
- Existing architecture/ADRs, VO/CAR, evidence, risks, worktree changes and project policy.
- Target level L0-L5; constraints and permissions (read-only, changes, merge, push, release, secrets, user data).
- Explicit gaps: unknown, assumed, contradicted, not tested, stale. Unknown is never PASS.

**No fixed waterfall:** revisit any level when later evidence reveals an invalid assumption. Verification work should be proportional to risks and actual action. Do not create boilerplate without an engineering purpose.

## L0 — Needs and validation

Determine whose benefit, essential properties, measurable scenario and excluded scope. Distinguish stakeholder-confirmed goals from assistant assumptions. Propose evidence that could falsify the user's claimed outcome. If the objective is ambiguous, S01 blocks the *dependent* irreversible decision, not safe exploration. If binding goals conflict, trigger S02 and use TRIZ analysis when material.

Output: approved or draft intent, assumptions, VO for unresolved success criteria; specify owner before suggesting approval.

## L1 — System and architecture

Describe architecture and key boundaries, nonfunctional properties, failure modes, trust assumptions and constraints. ADR should identify at least competing alternatives and why the choice might fail. Architectural review is evidence only for the architectural claim at that scope.

Material contradictions: CR-1 detect; CR-2 frame both requirements and affected properties; CR-3 ideal result/resources; CR-4 at least two structurally distinct strategies; CR-5 evaluate side effects/cost/new VO; CR-6 feed candidate to evidence/gate; CR-7 update from negative evidence. Use CAR template where appropriate.

Output: ADR/review, linked VO and possibly CAR; no claim of deployment readiness.

## L2 — Components and dependencies

Identify responsibilities, interfaces, state and failure boundaries, integration assumptions and dependency graph. Derive component contract claims and link them to source L0-L1 goals. Determine which action is actually blocked by each open VO and which safe work is provably independent.

Output: interface responsibilities, assumptions, impact-scope and VO mappings.

## L3 — Contracts and test oracles

Specify preconditions/postconditions, invariants, versions, transitions, errors and negative/boundary scenarios. Review **where the oracle came from** and whether it tests the original property rather than a convenient proxy. It is fine to establish scenarios without executable tests before code exists.

Output: contract and planned validation; missing critical oracle triggers S04 for dependent action.

## L4 — Implement and inspect

Make only authorized, reviewable code/config changes. Write/run relevant unit/component/integration tests once corresponding behavior exists. Preserve genuine RED and GREEN results if using TDD; RED-GREEN-REFACTOR is an optional implementation discipline, not a method requirement. Capture command, exit status, environment, actual logs, object version, inputs, time, limits and negative results. Static analysis/review does not itself prove system-level success.

If the same assumption drives repeated failures, optionally apply the *research-only* Premise Challenge. Determine whether failures were due to the product, environment, weak oracle or wrong premise. Do not invent new gates.

Output: code/diff, tests and actual evidence with traceability; update impacted VO after code changes.

## L5 — Integrated and accepted

Perform relevant E2E/recovery/operations/UX checks in the relevant environment. Identify exactly what the outcome demonstrates and where it does not apply. Confirm release acceptance, reviewer independence where required and external authorizations. Evaluate S05-S12 before sensitive action. A simulation/mock success cannot be described as a production pass.

Output: release or merge *decision record*; actual execution is still subject to tool/platform permissions.

## Local decision algorithm

1. Select requested action A, scope S and object version V; list dependency edges.
2. Select *only relevant* blocking VO and evidence. Check matching revision, source, oracle, run, scope and risk.
3. Evaluate each applicable S01-S12 trigger. Do not treat TRIZ as a thirteenth gate.
4. Choose gate status PASS / CONDITIONAL_PASS / BLOCKED / ESCALATED **separately** from agent action PROCEED / REVISE / INVESTIGATE / ESCALATE.
5. Record reasons, owner, required evidence/approval, residual risk and safe independent work B. A gate-blocked A does not imply B is blocked.
6. After requirement/policy/artifact changes, reevaluate impacted traceability and evidence (S09/S11).

## Tailoring

- Lite: compact intent/VO, local gate, cheap meaningful check, independent review by exception.
- Standard: documented architecture/contract, relevant VO and traceability, review of material decisions.
- Critical: threat/failure analysis, stronger provenance and independent review, tool-enforced boundaries and owner approval for dangerous actions. Block only the high-risk dependent operation when those controls are missing.

## Counterexample first

Try to uncover false proceeding and false stopping:
- A green unit test might not support the L5 persistence claim.
- An outdated CI report might be valid for a previous version only.
- A failed test may come from a broken fixture (INFRA_BLOCKED) rather than a product regression.
- A blocker on task-delete must not stop independent UI text editing.
- A correct contract and implementation may still diverge from L0 intent.
- S10 is not satisfiable by writing "approved" in model output.
