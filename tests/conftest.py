import os
from datetime import datetime, timedelta, timezone

# Safe test values; set before the app settings are imported.
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-0123456789abcdef")
os.environ.setdefault("GROQ_API_KEY", "test-key-not-real")

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from jose import jwt

from orchestrator.api.routes import agents as agents_module
from orchestrator.core.settings import settings
from orchestrator.gateway.middleware import JWTMiddleware
from orchestrator.orchestration.approvals import approval_store


@pytest.fixture(autouse=True)
def _fresh_approval_store():
    """Each test starts with an empty store and a lock bound to its own loop."""
    approval_store.reset()
    yield
    approval_store.reset()


@pytest.fixture
def executed(monkeypatch):
    """Replace the LLM-backed task runner; records every execution."""
    calls: list[tuple[str, str, str]] = []

    async def fake_run_agent_task(user_id: str, role: str, tool: str) -> dict:
        calls.append((user_id, role, tool))
        return {"status": "ok", "tool": tool}

    monkeypatch.setattr(agents_module, "run_agent_task", fake_run_agent_task)
    return calls


@pytest.fixture
def app(executed) -> FastAPI:
    application = FastAPI()
    application.add_middleware(JWTMiddleware)
    application.include_router(agents_module.router, prefix="/api/v1")

    @application.get("/health")
    async def health():
        return {"status": "ok"}

    return application


@pytest_asyncio.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def make_token():
    def _make(sub="user-1", role="admin", *, secret=None, algorithm=None,
              expires_in=300, drop=()):
        claims = {
            "sub": sub,
            "role": role,
            "exp": datetime.now(timezone.utc) + timedelta(seconds=expires_in),
        }
        for key in drop:
            claims.pop(key, None)
        return jwt.encode(
            claims,
            secret or settings.jwt_secret.get_secret_value(),
            algorithm=algorithm or settings.jwt_algorithm,
        )
    return _make


@pytest.fixture
def bearer():
    return lambda token: {"Authorization": f"Bearer {token}"}
