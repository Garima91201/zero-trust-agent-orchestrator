# Zero-Trust Asynchronous Agent Orchestrator

> A high-performance Python backend that manages concurrent AI agent requests,
> where every request must prove its identity and permissions before a single
> line of agent code runs.

---

## What This Is

Most AI systems bolt security on as an afterthought. This system is built
around a single principle: **trust nothing, verify everything — on every
request, without exception.**

A verified user with a valid token can still be denied. A denied request
never reaches the agent. An agent that hits a rate limit retries gracefully
without crashing. Every layer has one job and does only that job.

This is not a tutorial project. Every architectural decision was derived
from first principles and has a specific reason behind it.

---

## The Problem It Solves

Imagine 100 users sending requests to an AI agent simultaneously. Each
request needs to:

1. Prove the user is who they claim to be
2. Prove they are allowed to use the tool they requested
3. Run without blocking other users while waiting for the LLM
4. Recover gracefully if the LLM API is overloaded

A naive implementation fails at step 3 — one slow LLM call blocks everyone
else. This system solves all four with a layered architecture built on
Python's `asyncio`.

---

## Architecture — Three Layers

```
┌─────────────────────────────────────────────────────┐
│  Layer 1 — Security Gateway                         │
│  JWT middleware intercepts every request             │
│  Verifies signature, expiry, and role claims        │
│  Public paths allowlisted; everything else denied   │
├─────────────────────────────────────────────────────┤
│  Layer 2a — IAM Tool Registry                       │
│  Permission matrix: role → allowed tools            │
│  O(1) lookup using Python sets                      │
│  Checked before any agent code runs                 │
├─────────────────────────────────────────────────────┤
│  Layer 2b — Async Orchestrator                      │
│  Semaphore limits concurrent agent runs             │
│  Exponential backoff handles LLM rate limits        │
│  Event loop serves other requests during waits      │
├─────────────────────────────────────────────────────┤
│  Layer 3 — Agent Execution                          │
│  Groq LLM client (async, non-blocking)              │
│  Only reached after layers 1 and 2 pass             │
└─────────────────────────────────────────────────────┘
```

---

## Key Design Decisions

### Why pure ASGI middleware instead of FastAPI Depends()?

`Depends()` only runs after the router matches a URL. An unmatched route
bypasses it entirely. Middleware intercepts every request before the router
even looks at it — including unmatched routes, malformed paths, and
websocket upgrades. This is the only correct place for a security choke point.

### Why cooperative multitasking (asyncio) instead of threads?

In this system, the only reason a worker ever pauses is to wait for a
network response — from the LLM API, from the database, from the client.
That pause is predictable and voluntary. Cooperative multitasking is safer
here than preemptive (threads) because the stepping-aside moment is always
the same: `await`. There is no risk of a thread being interrupted mid-operation.

### Why a Semaphore for concurrency control?

Without a semaphore, 1000 simultaneous users create 1000 simultaneous LLM
calls. The API rate-limits all of them, all fail simultaneously, all retry
simultaneously — a thundering herd that cascades into total failure.

A semaphore of 10 means at most 10 LLM calls run at once. The other 990
wait cooperatively — without blocking the event loop — until a slot opens.

### Why exponential backoff instead of immediate retry?

If 10 workers all hit a rate limit and all retry in 1 second, they hit the
rate limit again simultaneously. Doubling the wait time on each failure
(1s → 2s → 4s → 8s) naturally spreads retries across time, reducing
collision probability exponentially.

### Why a permission matrix of sets instead of lists?

Checking `tool in {"database.read", "file.read"}` is O(1) — Python computes
a hash and checks one bucket. Checking `tool in ["database.read", "file.read"]`
is O(n) — Python checks each item sequentially. At scale, with thousands of
requests per second, this difference is measurable.

---

## Permission Matrix

| Tool | viewer | operator | admin |
|---|---|---|---|
| database.read | ✅ | ✅ | ✅ |
| database.write | ❌ | ❌ | ✅ |
| file.read | ✅ | ✅ | ✅ |
| file.delete | ❌ | ❌ | ✅ |
| api.call | ❌ | ✅ | ✅ |

---

## Project Structure

```
zero_trust_orchestrator/
│
├── .env                          # Secret keys — never commit this
├── pyproject.toml                # Dependencies
│
└── src/
    └── orchestrator/
        ├── main.py               # Entry point — mounts app and middleware
        │
        ├── core/
        │   └── settings.py       # Pydantic settings — reads from .env
        │
        ├── gateway/
        │   ├── auth.py           # JWT issuance, password hashing
        │   └── middleware.py     # Pure ASGI middleware — auth choke point
        │
        ├── iam/
        │   ├── permissions.py    # Permission matrix data
        │   └── registry.py       # is_allowed() — the permission check
        │
        ├── orchestration/
        │   ├── scheduler.py      # Semaphore-controlled task runner
        │   └── rate_limiter.py   # LLM client with exponential backoff
        │
        ├── api/
        │   └── routes/
        │       ├── auth.py       # POST /auth/login, /auth/register
        │       └── agents.py     # POST /agents/run
        │
        └── data/
            └── user_store.py     # Async JSON user store
```

---

## Tech Stack

| Concern | Library | Reason |
|---|---|---|
| Async web server | FastAPI + uvicorn | Native coroutine route handlers |
| JWT | python-jose | HS256 signing with expiry enforcement |
| Password hashing | passlib[bcrypt] | Constant-time comparison, cost factor 12 |
| Settings | pydantic-settings | Type-safe .env parsing, SecretStr protection |
| LLM | Groq (AsyncGroq) | Free tier, native async client, 500+ TPS |
| Validation | Pydantic v2 | Rust-backed, validates all I/O boundaries |

---

## What I Learned

The hardest part of this project was understanding how a single Python
thread manages multiple LLM calls simultaneously without any of them
blocking each other.

The key insight: `await` is not just syntax. It is a cooperative contract.
When a coroutine hits `await`, it is voluntarily saying *"I have nothing
useful to do right now — someone else can run."* The event loop is not a
manager that forcibly switches workers. It is a scheduler that runs whoever
is ready, and parks whoever is waiting.

Once I understood that, the entire async LLM client pattern clicked:
the client sends a request, hits `await`, steps aside, and the event loop
serves 99 other requests while the LLM thinks. No threads. No blocking.
One loop, cycling at microsecond speed through whoever is ready.

---

## Future Work

### Audit Log (Architectural)
Record every tool call — who made it, which tool, whether it was allowed,
and the result. This completes the zero trust model: authentication proves
identity, authorization enforces permissions, the audit log provides
accountability. Without it, zero trust is only two-thirds implemented.

### Per-User Rate Limiting (Architectural)
A verified operator can currently make unlimited requests. A token bucket
per `user_id` would cap requests per minute, preventing any single user
from consuming the entire semaphore pool and starving others.

---

## Quick Start

See [RUNNING.md](docs/RUNNING.md) for full setup instructions.

```bash
# Clone and set up
git clone <your-repo>
cd zero_trust_orchestrator
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt

# Configure
cp .env.example .env
# Add your GROQ_API_KEY to .env

# Run
$env:PYTHONPATH = "src"
venv\Scripts\python.exe src/orchestrator/main.py
```

---

*Built from first principles — every architectural decision has a reason.*

## Testing

pip install -e ".[dev]"
pytest

58 tests cover JWT verification (missing, expired, forged and wrong-algorithm tokens), the role-by-tool permission matrix, the approval gate, retry/backoff timing, and 50-request concurrent runs. The LLM is mocked, so no API key is needed.

## Human-in-the-Loop approval gate

High-risk tools (`database.write`, `file.delete`) never run on the first request. `POST /api/v1/agents/run` returns `202` with an `approval_id`, and an admin must approve before anything executes.

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/agents/run` | Run a tool, or park a high-risk one for approval |
| `GET /api/v1/agents/approvals` | List pending requests (admin only) |
| `GET /api/v1/agents/approvals/{id}` | Check a request (requester or admin) |
| `POST /api/v1/agents/approvals/{id}/approve` | Approve and execute once (admin only) |
| `POST /api/v1/agents/approvals/{id}/reject` | Reject without executing (admin only) |

Decisions are atomic, so concurrent approvals execute the tool at most once. See [docs/APPROVAL_FLOW.md](docs/APPROVAL_FLOW.md).
