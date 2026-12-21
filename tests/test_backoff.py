"""Exponential-backoff retry logic for LLM calls (no network, no real waiting)."""
from types import SimpleNamespace

import pytest

from orchestrator.orchestration import rate_limiter


def _ok(text="done"):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


class _FakeCompletions:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def sleeps(monkeypatch):
    recorded: list[float] = []

    async def fake_sleep(delay):
        recorded.append(delay)

    monkeypatch.setattr(rate_limiter.asyncio, "sleep", fake_sleep)
    return recorded


def _install(monkeypatch, outcomes):
    fake = _FakeCompletions(outcomes)
    monkeypatch.setattr(rate_limiter, "client",
                        SimpleNamespace(chat=SimpleNamespace(completions=fake)))
    return fake


async def test_success_on_first_try_never_sleeps(monkeypatch, sleeps):
    fake = _install(monkeypatch, [_ok("hello")])
    assert await rate_limiter.call_llm_with_backoff("u1", "api.call") == "hello"
    assert fake.calls == 1
    assert sleeps == []


async def test_retries_then_succeeds_with_doubling_waits(monkeypatch, sleeps):
    fake = _install(monkeypatch, [RuntimeError("429"), RuntimeError("429"), _ok("recovered")])
    assert await rate_limiter.call_llm_with_backoff("u1", "api.call") == "recovered"
    assert fake.calls == 3
    assert sleeps == [1, 2]


async def test_gives_up_after_four_attempts(monkeypatch, sleeps):
    fake = _install(monkeypatch, [RuntimeError("down")] * 4)
    with pytest.raises(RuntimeError):
        await rate_limiter.call_llm_with_backoff("u1", "api.call")
    assert fake.calls == 4
    assert sleeps == [1, 2, 4]
