from __future__ import annotations

from pathlib import Path

from app.integrations.google_drive.structure_preparse import structure_preparse
from app.integrations.google_drive.tidy_quality_gate import tidy_passes_quality_gate

_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "drive"


def test_structure_preparse_expands_multi_amount_row() -> None:
    raw = _FIXTURES.joinpath("budget_raw.txt").read_text(encoding="utf-8")
    expanded = structure_preparse(raw)
    assert "Value 1:" in expanded
    assert "\u2014" not in expanded


def test_quality_gate_rejects_identity() -> None:
    raw = "same line 10 € 20 € 30 €"
    assert tidy_passes_quality_gate(raw=raw, tidy=raw) is False


def test_quality_gate_accepts_structured_expansion() -> None:
    raw = "Item - 10 € - 20 €"
    tidy = "Item:\n  - Value 1: 10 €\n  - Value 2: 20 €"
    assert tidy_passes_quality_gate(raw=raw, tidy=tidy) is True
