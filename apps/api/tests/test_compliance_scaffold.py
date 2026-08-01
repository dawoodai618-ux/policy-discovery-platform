"""G4 scaffold (M3): the compliance artifacts exist and the control→TSC mapping is started.

G4 (accessibility + assurance) becomes *enforcing* in M6 with the published ACR; here it
enters as a scaffold gate. Marked ``g4`` so it runs in the non-bypassable gates job.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.g4


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "CLAUDE.md").is_file():
            return parent
    raise AssertionError("repo root (CLAUDE.md) not found above this test")


COMPLIANCE = _repo_root() / "docs" / "compliance"
REQUIRED = (
    "README.md",
    "soc2-control-mapping.md",
    "subprocessor-register.md",
    "dpa-template.md",
    "data-retention-and-deletion.md",
    "no-training-on-customer-data.md",
)


def test_all_compliance_artifacts_exist() -> None:
    missing = [name for name in REQUIRED if not (COMPLIANCE / name).is_file()]
    assert not missing, f"missing ADR-049 B0 artifacts: {missing}"


def test_control_mapping_is_started_against_soc2_tsc() -> None:
    text = (COMPLIANCE / "soc2-control-mapping.md").read_text(encoding="utf-8")
    assert "Trust Services Criteria" in text
    # The mapping must reference concrete Common Criteria, not just name the framework.
    assert "CC6.1" in text and "CC8.1" in text


def test_subprocessor_register_names_content_bearing_processors() -> None:
    text = (COMPLIANCE / "subprocessor-register.md").read_text(encoding="utf-8")
    # The generation provider and the observability layer are the two Chain E findings.
    assert "Anthropic" in text
    assert "observability" in text.lower()
