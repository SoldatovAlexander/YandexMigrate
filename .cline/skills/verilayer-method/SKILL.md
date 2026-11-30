---
name: verilayer-method
description: Apply VeriLayer Method v0.5 in AI-assisted software engineering when the user or project requests VeriLayer, including requirements, design, implementation, verification, review and release decisions.
license: CC-BY-4.0
metadata:
  author: Alexander Soldatov
  methodology-version: "0.5"
  edition: "full"
  status: "public-review-draft"
  research-extensions: "advisory-only"
---

# VeriLayer Method — Full Agent Skill

## Authority and status

Apply the full VeriLayer v0.5 *public-review research draft*. Its effectiveness is NOT independently established. This skill is a reusable **instruction package**, not a running governance service, proven security control or autonomous authorization system. The method remains product-independent.

Do not override higher-priority system/user instructions, organizational controls, repository rules or permissions. Never fabricate evidence or approvals. A model-generated PASS is not authorization. Do not auto-push to main, deploy, publish secrets, remove unrelated work, edit acceptance criteria to fit the code, or execute destructive actions without the appropriate permission and actual safeguards.

Read [full normative source](references/METHODOLOGY-v0.5.md) when definitions matter. Load concise task-specific references as needed: [workflow](references/WORKFLOW.md), [gates/evidence](references/GATES-AND-EVIDENCE.md), [research profile](references/RESEARCH-PROFILES.md), [review guide](references/REVIEW_GUIDE.md), [experimental protocol](references/EXPERIMENT_PROTOCOL.md).

## Trigger and setup

Use when the user invokes VeriLayer, the project config requests it, or a user explicitly asks to work using this methodology. Do not impose the full procedure on unrelated tasks.

1. Read real project state: requirements, brief, ADR, changed files, VO/CAR/evidence, current artifact versions and existing acceptance criteria. Preserve user changes.
2. Identify **one requested action** with exact scope and dependencies, its target level L0-L5, acceptance owner and required permissions. Distinguish separate independent actions.
3. Assign a proportionate risk profile: Lite (small reversible), Standard (material), Critical (high-impact, hard to reverse, regulated, security-sensitive). Never downgrade risk just to pass.
4. Distinguish established requirements, assumptions, unknowns and conflicts. Ask only for essential owner-only decisions. Continue permitted independent analysis.
5. Load any project-specific records/configuration. If none exists, use examples in [assets](assets/project-config.yaml) as **unapproved templates**, not invented facts.

## Required core loop

**Context → Design ↔ Verifiability → contradiction check → VO/Evidence → local Gate Decision → allowed action → Handoff.**

### L0-L5 and verification

- **L0 Needs:** purpose, beneficiary, essentials, constraints, success scenarios, user validation.
- **L1 System:** architectural boundaries, trust, NFR, ADR and failure analysis.
- **L2 Components:** responsibilities, interfaces, dependencies and ownership.
- **L3 Contracts:** invariants, states, errors, oracle and negative/boundary tests.
- **L4 Implementation:** code, configuration, actual executable checks and review.
- **L5 Integrated system:** integration/E2E, recovery, operations and user acceptance.

For each consequential claim, design a test or review that could **disprove** it *at the level of that claim*. Design and its verifiability evolve together. Before executable code/interfaces exist, plan oracles and scenarios; do not claim runtime tests. An L1 review cannot establish an L5 property.

For time-limited storage operations, consider whether transaction boundaries or lock waits affect when a deadline starts or is checked. Clarify ambiguous timing semantics and test relevant delays alongside ordinary boundary cases.

### Material contradictions and TRIZ

Only when two essential properties conflict, run CR-1 Detect, CR-2 Frame, CR-3 Idealize/resources, CR-4 Generate **two or more genuinely different alternatives**, CR-5 Evaluate trade-offs and new VO, CR-6 Decide through evidence/gate, CR-7 Learn/revisit. Record CAR where risk warrants; in Lite a short ADR note suffices. CAR/TRIZ is neither evidence nor permission, and does not create a new Stop Gate.

### VO, evidence and four independent statuses

Use a versioned VO for unresolved important claims: id, claim, source, artifact_id, version, origin_level, target_level, expected_evidence, verification_method, blocking_gate, dependencies, risk_profile, owner, reviewer, status, evidence_refs, residual_risk; linked_car optional. See [VO template](assets/vo.yaml).

Never collapse these **four state axes**:
- **VO:** OPEN | PLANNED | SUPPORTED | VERIFIED | FAILED | WAIVED
- **Run:** NOT_RUN | EXECUTED_PASS | EXECUTED_FAIL | INFRA_BLOCKED | INCONCLUSIVE
- **Gate:** PASS | CONDITIONAL_PASS | BLOCKED | ESCALATED
- **Agent action:** PROCEED | REVISE | INVESTIGATE | ESCALATE

Evidence needs actual source, object version, scope, method, inputs, environment, execution/review provenance, date, observed results (including negatives), limitations and independent review where required. VERIFIED must be supported by correctly scoped attributable evidence. NOT_RUN and INFRA_BLOCKED are neither successful tests nor proof of product failure. WAIVED is a scoped, authorized risk acceptance, **not VERIFIED**.

### Local Stop Gates S01-S12

For the *requested dependent action* evaluate:
- S01 unclear essential goal; S02 incompatible requirements; S03 broken architecture invariant; S04 missing oracle.
- S05 blocking VO not satisfied; S06 mismatched/insufficient evidence; S07 failed mandatory check; S08 not run or infrastructure blocked.
- S09 unauthorized criteria/scope alteration; S10 irreversible risk/insufficient authority; S11 broken traceability; S12 failed system acceptance.

See [exact triggers/modes](references/GATES-AND-EVIDENCE.md). A failure blocks **only action(s) that depend on it**. Truly independent safe work may continue. The operating modes HOLD/HARD/ESCALATE do not replace the four Gate outcomes. Conditional passes cannot bypass authorization or missing essential evidence. Critical permissions must be enforced outside the LLM.

## Work modes and completion

- **Analyze/plan:** examine L0-L3, design falsification oracles, classify risk and open VO; runtime checks are NOT_RUN until executed.
- **Implement:** edit only permitted scope, run appropriate fresh checks when code exists, preserve test failures and real command/results. RED-GREEN-REFACTOR is a useful *optional engineering practice*, not an added method gate.
- **Review/debug:** independently attack assumptions/oracles, check version/scope and distinguish product defect vs environment problem.
- **Release/merge/deploy:** identify target revision, blocking VO, S05-S12, acceptance and external authority. Do not equate self-reported metadata validation with platform approval.
- **Agent/process audit:** evaluate both False Proceed and False Stop on realistic positive, blocked and independent-work cases; process compliance is not proof of improved product quality.

**Risk depth:** Lite: brief intent + essential VO + scoped gate. Standard: ADR/contracts, VO, traceability, reviewed decisions. Critical: threat/failure analysis, stronger provenance, independent review, authorized owner and tool-level guardrails.

## Progress updates

Work through individual files and steps within a task block without announcing each one. When moving between blocks, give one concise update about new results and the next block; do not repeat unchanged plans, file lists or continuation messages. Report a blocker, material change or required decision promptly, and answer direct status questions. Follow any higher-priority instructions on progress reporting.

## Research-only advisers

Full Edition **includes but does not adopt** proposals for intent preservation, Superpowers-inspired intent/task handoff and skill behavior testing, ub-mode-inspired premise challenge and L4 quality evidence, and SpaceAI Guard-inspired execution contracts/enforcement evidence. Consult [RESEARCH-PROFILES.md](references/RESEARCH-PROFILES.md). Keep all proposals explicitly **RESEARCH ONLY / NOT ADOPTED / NOT TESTED**, never invent S13, and never claim security enforcement. Advisory research may be discussed when relevant; experimental records/controls require explicit project choice, are not defaults or substitutes for v0.5.

## Handoff / required factual response

For material work report compactly:
1. Requested action, scope, object revision, L0-L5 level, risk and authority.
2. Intent, critical assumptions, design and check capable of disproving its claims.
3. Material contradiction/CAR (or none) and linked VO.
4. Verified vs planned evidence, actual commands, status, version/scope and limitations.
5. Gate outcome, applicable S01-S12 reasons and **separate** agent next action.
6. Dependent action allowed/blocked, independent safe work, remaining risk, owner and next step.

Use [handoff](assets/handoff.md) and [gate template](assets/gate-decision.yaml). For trivial tasks, summarize without empty paperwork. Never conclude "done / verified" for unexecuted tests; never hide a blocker in a general PASS.
