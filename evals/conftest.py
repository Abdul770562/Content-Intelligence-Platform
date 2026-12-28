"""Shared by the evaluation tests."""

import pytest


@pytest.fixture(autouse=True)
def _checker_without_the_independent_verifier(monkeypatch):
    """Tests never load the real verifier model (D-036)."""
    monkeypatch.setenv("GROUNDWORK_VERIFIER_MODE", "qwen")
    monkeypatch.delenv("GROUNDWORK_DECOMPOSE", raising=False)  # off, as by default (D-037)


@pytest.fixture(scope="session", autouse=True)
def _no_injection_classifier():
    """Nor the injection classifier (D-040), also in fixtures shared by a module."""
    from groundwork import injection

    def no_model(settings):
        raise RuntimeError("Tests never load the injection classifier.")

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GROUNDWORK_INJECTION_CLASSIFIER", "false")
        patch.setattr(injection, "DebertaScorer", no_model)
        yield
