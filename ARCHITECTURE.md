# Architecture Decision Record

This document explains every significant design decision in the
Zero-Trust Async Agent Orchestrator — what was chosen, what was
rejected, and why.

---

## Decision 1 — Cooperative vs Preemptive Multitasking

**Chose:** `asyncio` (cooperative)
**Rejected:** Threading (preemptive)

### Why cooperative wins for this use case

In preemptive multitasking (threads), the OS forcibly pauses workers
at unpredictable moments. Two threads can touch the same data
simultaneously, causing race conditions. Preventing this requires
locks, which add complexity and can cause deadlocks.

In cooperative multitasking (asyncio), a worker only pauses when it
explicitly says `await`. In this system, the only reason a worker
ever pauses is to wait for a network response. That moment is
predictable, voluntary, and always safe to switch on.

The result: zero race conditions, zero locks needed for the request
handling layer, and a single thread serving hundreds of concurrent
requests.

### The event loop mental model

```
Event loop cycle (runs thousands of times per second):

  Is any coroutine ready to run?  → Run it until it hits await
  Did any network response arrive? → Wake the coroutine that was waiting
  Is anything ready now?           → Run it
  ... repeat forever
```

---

## Decision 2 — Pure ASGI Middleware vs FastAPI Depends()

**Chose:** Pure ASGI middleware (`__call__` protocol)
**Rejected:** `BaseHTTPMiddleware` and `Depends()`

### Why not Depends()?

`Depends()` only fires after FastAPI's router matches a URL to a
handler. A request to an unregistered route bypasses it entirely.
Security must not depend on the router finding a match.

### Why not BaseHTTPMiddleware?

`BaseHTTPMiddleware` buffers the entire request body before calling
your code. For streaming agent responses (multi-KB LLM outputs),
this buffer defeats the purpose of async streaming — the client
waits for the entire response before receiving anything.

### Why pure ASGI?

Pure ASGI middleware receives `scope`, `receive`, and `send` directly.
It passes them through untouched to the inner app. Streaming works
because `send` is never wrapped or buffered. Security works because
every request — matched or not — passes through `__call__`.

```python
async def __call__(self, scope, receive, send):
    # runs for EVERY request, BEFORE routing
    # passes send through untouched — streaming preserved
    await self.app(scope, receive, send)
```

---

## Decision 3 — Default Deny vs Default Allow

**Chose:** Default deny — explicit allowlist for public paths
**Rejected:** Default allow — explicit denylist for protected paths

### Why default deny?

With default allow, every new route is public until someone remembers
to protect it. One forgotten route = one open door.

With default deny, every new route is protected until someone
explicitly adds it to the public allowlist. One forgotten allowlist
entry = one broken public endpoint. That is a bug, not a
vulnerability.

Zero trust is default deny by definition.

```python
# Explicit allowlist — everything else is denied
PUBLIC_PATHS = {"/api/v1/auth/login", "/api/v1/auth/register", "/health"}
```

---

## Decision 4 — Permission Matrix as Dict of Sets

**Chose:** `dict[str, set[str]]`
**Rejected:** List of dicts, database lookup per request

### Why sets?

`tool in set` is O(1) — Python hashes the string and checks one
memory location. `tool in list` is O(n) — Python checks each item
sequentially. At 1000 requests/second with 50 tools per role, this
difference is measurable.

### Why not a database lookup?

Permission rules are static — they change only when a developer
deploys new code. Loading them from a database on every request
adds a network round-trip (5-50ms) to every single tool call, for
data that never changes at runtime.

Load once at startup. Keep in memory. Look up in microseconds.

```python
PERMISSIONS: dict[str, set[str]] = {
    "operator": {"database.read", "file.read", "api.call"},
}

def is_allowed(role: str, tool: str) -> bool:
    return tool in PERMISSIONS.get(role, set())  # O(1)
```

---

## Decision 5 — Semaphore for Concurrency Control

**Chose:** `asyncio.Semaphore(10)`
**Rejected:** Unlimited concurrency, thread pool executor

### Why limit concurrency?

Without a limit, 1000 simultaneous users create 1000 simultaneous
LLM calls. The LLM API rate-limits all of them simultaneously. All
1000 retry simultaneously. The API rate-limits them again. This
cascading failure is called a thundering herd.

A semaphore of 10 means at most 10 LLM calls run at once. The
other 990 wait cooperatively — without blocking the event loop.
The LLM API sees a steady stream of 10 concurrent calls, well
within rate limits.

### Why async with, not manual acquire/release?

```python
# WRONG — slot lost forever if exception occurs
await semaphore.acquire()
result = await call_llm()  # crashes here
semaphore.release()        # never reached

# CORRECT — slot always released, even on exception
async with semaphore:
    result = await call_llm()  # crashes here — slot still released
```

`async with` is a context manager. It guarantees release on exit,
whether the exit is normal, an exception, or a cancellation.

---

## Decision 6 — Exponential Backoff

**Chose:** Exponential backoff (1s → 2s → 4s → 8s)
**Rejected:** Immediate retry, fixed-interval retry

### Why not immediate retry?

If 10 workers all hit a rate limit and all retry in 0 seconds, they
all hit the rate limit again at the same moment. The collision
probability is 100%.

### Why not fixed interval?

Fixed interval (retry every 1s) reduces but does not eliminate
collisions. If workers started at the same time, they stay in sync.

### Why exponential?

Doubling the wait time on each failure means workers that started
together naturally drift apart. After 3 retries, workers are spread
across a 1+2+4=7 second window. Collision probability drops
exponentially with each retry.

```
Attempt 1 failed → wait 1s  → retry
Attempt 2 failed → wait 2s  → retry
Attempt 3 failed → wait 4s  → retry
Attempt 4 failed → wait 8s  → give up
```

---

## Decision 7 — JWT for Authentication

**Chose:** JWT (stateless, self-contained tokens)
**Rejected:** Session cookies, database session tokens

### Why JWT?

A database session token requires a database lookup on every request
to verify the session is still valid. At 1000 requests/second, that
is 1000 database calls per second just for authentication.

A JWT is self-contained. The signature is verified mathematically —
no database, no network, no round-trip. Verification takes
microseconds and scales to any request volume.

### Why 30-minute expiry?

A stolen JWT without expiry is a permanent key to the system.
A stolen JWT that expires in 30 minutes has a 30-minute blast radius.
Short expiry + refresh tokens is the industry standard for balancing
security and usability.

### Why bcrypt for passwords?

bcrypt is intentionally slow — ~250ms per hash at cost factor 12.
This is a feature, not a bug. It makes brute-force attacks
prohibitively expensive: 1000 guesses/second becomes 4 guesses/second.

passlib's `verify()` uses constant-time comparison — immune to timing
attacks that measure how long string comparison takes to find a match.

---

## What This Architecture Does Not Yet Have

### Audit Log
Every tool call should be recorded: who, what tool, when, allowed
or denied, result. This is the third pillar of zero trust —
accountability. Authentication + authorization without audit is
two-thirds of a security model.

### Per-User Rate Limiting
The semaphore limits total concurrent agents but not per-user usage.
A single operator could acquire all 10 semaphore slots simultaneously,
starving other users. A token bucket per `user_id` would cap each
user's request rate independently.

### Persistent Storage
The JSON user store is suitable for prototyping. Production requires
a proper database (PostgreSQL) with ACID transactions, crash recovery,
and connection pooling. The `AsyncUserStore` interface is designed
for this swap — only `user_store.py` needs to change.

Approval requests are held in memory and are lost on restart; a database table would make them durable. Agent tasks are LLM-backed simulations: the permission layer is real, but tools such as database.write do not touch a real database.
