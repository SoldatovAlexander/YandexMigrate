"""Документация: шаблон свидетельств обязан разбираться как YAML."""

from __future__ import annotations

from pathlib import Path

import pytest


def test_evidence_template_parses_and_has_required_fields() -> None:
    yaml = pytest.importorskip("yaml")
    path = Path(__file__).resolve().parent.parent / "docs" / "EVIDENCE-TEMPLATE.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    required = (
        "PLATFORM",
        "OS_VERSION",
        "YANDEX_BROWSER_VERSION",
        "BRAVE_VERSION",
        "SOURCE_PROFILE",
        "TARGET_PROFILE",
        "TOOL_REVISION",
        "STEPS",
        "RESULT",
    )
    for key in required:
        assert key in data, key
    # Шаблон не должен выглядеть заполненным свидетельством.
    for key in required:
        if key not in ("STEPS", "RESULT"):
            assert data[key] is None, key
    assert data["RESULT"]["pair_verified"] is None