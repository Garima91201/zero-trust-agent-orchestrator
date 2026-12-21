# Human-in-the-Loop approval flow

High-risk tools (`database.write`, `file.delete`) are never executed on the first request.

1. **Request** - `POST /api/v1/agents/run` with `{"tool": "file.delete"}`.
   The JWT and role are checked first (401 / 403). If the role may use the tool,
   the API answers `202 Accepted` with an `approval_id` and runs nothing.
2. **Review** - an admin lists `GET /api/v1/agents/approvals` (pending only).
3. **Decide** - `POST /api/v1/agents/approvals/{id}/approve` or `/reject` (admin only).
   The pending -> approved/rejected change is atomic (one `asyncio.Lock`), so a request
   can be decided once. Later attempts return `409`; concurrent approvals run the tool once.
4. **Poll** - the requester (or an admin) reads `GET /api/v1/agents/approvals/{id}`.
   Everyone else gets `404`.

Approval requests live in memory and are lost on restart.
