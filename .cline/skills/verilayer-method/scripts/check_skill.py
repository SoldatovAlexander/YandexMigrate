#!/usr/bin/env python3
"""Check the VeriLayer Agent Skill PACKAGE, not evidence, authorization or gates.

Copyright 2026 Alexander Soldatov. Licensed under Apache License 2.0.
No network, no third-party Python dependencies, no permission enforcement.
"""
from pathlib import Path
import re
import sys

REQUIRED = [
    "SKILL.md", "README.md",
    "references/METHODOLOGY-v0.5.md",
    "references/WORKFLOW.md",
    "references/GATES-AND-EVIDENCE.md",
    "references/RESEARCH-PROFILES.md",
    "references/EXPERIMENT_PROTOCOL.md",
    "references/REVIEW_GUIDE.md",
    "references/INTENT-PRESERVATION-HYPOTHESIS.md",
    "references/SUPERPOWERS-PROCESS-HYPOTHESIS.md",
    "references/RUNTIME-ENFORCEMENT-HYPOTHESIS.md",
    "references/UB-MODE-ENGINEERING-DISCIPLINE-ASSESSMENT.md",
    "assets/project-config.yaml", "assets/vo.yaml",
    "assets/car.yaml", "assets/evidence.yaml",
    "assets/gate-decision.yaml", "assets/intent-baseline.yaml",
    "assets/handoff.md", "assets/task-card.md",
    "LICENSE-DOCS", "LICENSE-CODE", "references/PROVENANCE.md",
]
CHECKED_MARKDOWN = [
    "SKILL.md", "README.md", "references/WORKFLOW.md",
    "references/GATES-AND-EVIDENCE.md",
    "references/RESEARCH-PROFILES.md",
]

def validate(root: Path):
    problems = []
    if not root.is_dir():
        return ["Skill directory does not exist: " + str(root)]
    for relative in REQUIRED:
        if not (root / relative).is_file():
            problems.append("Missing: " + relative)
    skill = root / "SKILL.md"
    if skill.is_file():
        body = skill.read_text(encoding="utf-8")
        if not body.startswith("---\n") or "\n---\n" not in body[4:]:
            problems.append("SKILL.md: missing YAML frontmatter")
        else:
            front = body.split("\n---\n", 1)[0][4:]
            name = re.search(r"(?m)^name:\s*(.*)$", front)
            desc = re.search(r"(?m)^description:\s*(.*)$", front)
            if not name or name.group(1).strip(" '\"") != root.name:
                problems.append("SKILL.md: name must match folder name")
            if not desc or not desc.group(1).strip():
                problems.append("SKILL.md: missing description")
            elif len(desc.group(1)) > 1024:
                problems.append("SKILL.md: description exceeds 1024 characters")
            elif not desc.group(1).lstrip().startswith(("'", '"')) and re.search(r":(?:\s|$)", desc.group(1)):
                problems.append("SKILL.md: unquoted description contains a YAML mapping separator")
        for essential in ["S01", "S12", "NOT_RUN", "WAIVED", "L0", "L5"]:
            if essential not in body:
                problems.append("SKILL.md: missing core anchor " + essential)
    # Check only authored skill docs: research snapshots retain original repo-relative links.
    links = re.compile(r"(?<!!)\[[^]]+\]\(([^)]+)\)")
    for relative in CHECKED_MARKDOWN:
        source = root / relative
        if not source.is_file():
            continue
        for url in links.findall(source.read_text(encoding="utf-8")):
            url = url.split("#", 1)[0].strip()
            if not url or "://" in url or url.startswith("mailto:"):
                continue
            if not (source.parent / url).exists():
                problems.append("Broken relative link in " + relative + ": " + url)
    return problems

def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent).resolve()
    errors = validate(root)
    if errors:
        for error in errors:
            print("ERROR:", error, file=sys.stderr)
        return 1
    print("PASS: package structure, basic metadata checks and local links")
    print("NOTE: this is not a full YAML validator; no runtime policy, test execution, evidence or approval was validated")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
