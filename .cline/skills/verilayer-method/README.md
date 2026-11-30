# VeriLayer Method — Full Agent Skill

Reusable **Agent Skills** package for product-independent VeriLayer v0.5 (PUBLIC REVIEW / NOT EXPERIMENTALLY VALIDATED). The main entrypoint is [SKILL.md](SKILL.md).

## Install (project-level)

Copy the **entire** directory, not only SKILL.md, to the target project's skills folder:

| Agent | Target directory |
| --- | --- |
| Cline | .cline/skills/verilayer-method/ |
| Codex | .agents/skills/verilayer-method/ |
| Cursor | .cursor/skills/verilayer-method/ |
| Claude Code | .claude/skills/verilayer-method/ |
| OpenCode | .opencode/skills/verilayer-method/ |

Global paths vary with installation and agent version. Refresh/restart agent session after copying. Do not overwrite existing agent rules, AGENTS.md, CLAUDE.md, acceptance criteria or permissions. The skill is loaded *on demand* using its name/description.

**Example for Cline**, execute in the TARGET project, replacing SOURCE_PATH:

~~~bash
mkdir -p .cline/skills
cp -R SOURCE_PATH/verilayer-method .cline/skills/verilayer-method
python3 .cline/skills/verilayer-method/scripts/check_skill.py .cline/skills/verilayer-method
~~~

The Python check inspects **package structure only**, not safety, authority or the actual status of any gate.

## Starter prompt (RU)

> Примени skill verilayer-method Full Edition к текущей задаче. Определи L0–L5, нужный уровень проверки, scope, риск Lite/Standard/Critical, существенные VO, evidence и локальные S01–S12. При реальном конфликте используй CAR/ТРИЗ. Исследовательские дополнения рассматривай лишь как advisory, а не правила v0.5. Не объявляй PASS без фактических свидетельств и не выполняй необратимые действия без полномочий.

## Contents and version boundary

- SKILL.md: portable agent process and handoff.
- references/METHODOLOGY-v0.5.md: **complete v0.5** text copied by identical Git blob from repository source.
- references/WORKFLOW.md: working instructions by L0-L5.
- references/GATES-AND-EVIDENCE.md: exact gate conditions, axes and provenance.
- references/RESEARCH-PROFILES.md: optional proposals and strict non-normative separation.
- references/EXPERIMENT_PROTOCOL.md and REVIEW_GUIDE.md: scientific evaluation/critique.
- references/ research documents: intent, Superpowers, runtime enforcement, ub-mode; all **NOT ADOPTED / NOT TESTED**.
- assets/: blank illustrative record templates; no fake approval or verification.
- scripts/check_skill.py: only local packaging sanity check.
- references/PROVENANCE.md: exact source snapshots, Git blob hashes and status.
- tests/test_structure.py: unit tests for package structure only.
- LICENSE-DOCS / LICENSE-CODE: self-contained license texts.

**Attribution:** We acknowledge the conceptual contributions of Albert Toma (The Book), Jesse Vincent/obra (Superpowers), Robert C. Martin (ub-mode), and SpaceAI-UAG (SpaceAI Guard) without implying their authorship or endorsement of VeriLayer. No third-party implementation or protected source text is copied into this skill.

Methodology/instructions/templates: CC BY 4.0. Checker source: Apache-2.0, per repository licenses [CC BY 4.0](LICENSE-DOCS) and [Apache-2.0](LICENSE-CODE). VeriLayer remains a provisional name, with no claimed trademark clearance.
