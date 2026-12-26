"""Shared by the evaluation tests."""

import pytest


@pytest.fixture(autouse=True)
def _checker_without_the_independent_verifier(monkeypatch):
    """Tests never load the real verifier model (D-036)."""
    monkeypatch.setenv("GROUNDWORK_VERIFIER_MODE", "qwen")
    monkeypatch.delenv("GROUNDWORK_DECOMPOSE", raising=False)  # off, as by default (D-037)
