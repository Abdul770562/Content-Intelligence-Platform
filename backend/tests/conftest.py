"""Fixtures shared by the API tests."""

import pytest
from fastapi.testclient import TestClient

from groundwork import api, injection
from groundwork.db import Database
from test_agent import Scripted
from test_revision import judge


@pytest.fixture(autouse=True)
def _checker_without_the_independent_verifier(monkeypatch):
    """Tests never load the real verifier model (D-036): they check with Qwen's judge alone, and
    test the verifier with scripted scores."""
    monkeypatch.setenv("GROUNDWORK_VERIFIER_MODE", "qwen")
    monkeypatch.delenv("GROUNDWORK_DECOMPOSE", raising=False)  # off, as by default (D-037)


@pytest.fixture(scope="session", autouse=True)
def _no_injection_classifier():
    """Nor the injection classifier (D-040), also in fixtures shared by a module: its tests
    script it, and the real one can't load."""

    def no_model(settings):
        raise RuntimeError("Tests never load the injection classifier.")

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GROUNDWORK_INJECTION_CLASSIFIER", "false")
        patch.setattr(injection, "DebertaScorer", no_model)
        yield


class Agreeable:
    """An embedder that finds every word close to every other. Tests never load the embedding
    model (D-046); with this one, alignment flags only what its closed word classes find, and
    its own tests choose their similarities."""

    name = "agreeable"

    def similarities(self, left, right):
        # Words and short labels are all close; whole sentences only to themselves, so that
        # repeats and paragraphs (D-047) go by the words, as they did before.
        def close(a, b):
            whole = a.rstrip().endswith((".", "!", "?")) or b.rstrip().endswith((".", "!", "?"))
            return 1.0 if a == b or not (whole or max(len(a.split()), len(b.split())) > 4) else 0.0

        return [[close(a, b) for b in right] for a in left]


@pytest.fixture(scope="session", autouse=True)
def _no_embedding_model():
    from groundwork import embed

    def no_model(*_, **__):
        raise RuntimeError("Tests never load the embedding model.")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(embed, "BgeSmall", no_model)
        embed.use(Agreeable())
        yield
        embed.use(None)


@pytest.fixture
def start(tmp_path):
    """Start the application on the same folder, as often as a test needs."""
    clients = []

    def _start(*replies, judge=judge, **options):
        model = replies[0] if replies and hasattr(replies[0], "chat") else Scripted(*replies)
        app = api.create_app(Database(tmp_path), model, judge, **options)
        client = TestClient(app, base_url="http://127.0.0.1")
        client.__enter__()
        clients.append(client)
        return client

    yield _start
    for client in clients:
        client.__exit__(None, None, None)
