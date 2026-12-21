"""In-memory store for Human-in-the-Loop (HITL) approval requests.

Every state transition happens inside one asyncio.Lock, so a request can be
decided exactly once even when several reviewers click "approve" at the same
moment. The store is in-memory: pending requests are lost on restart. Swap it
for a database table to make approvals durable.
"""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ApprovalError(Exception):
    pass


class ApprovalNotFound(ApprovalError):
    pass


class ApprovalAlreadyDecided(ApprovalError):
    pass


@dataclass
class ApprovalRequest:
    approval_id: str
    requester_id: str
    requester_role: str
    tool: str
    status: str = "pending"  # pending | approved | rejected
    created_at: str = field(default_factory=_now)
    decided_by: str | None = None
    decided_at: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class ApprovalStore:
    def __init__(self) -> None:
        self._items: dict[str, ApprovalRequest] = {}
        self._lock = asyncio.Lock()

    async def create(self, requester_id: str, requester_role: str, tool: str) -> ApprovalRequest:
        async with self._lock:
            req = ApprovalRequest(uuid.uuid4().hex, requester_id, requester_role, tool)
            self._items[req.approval_id] = req
            return replace(req)

    async def get(self, approval_id: str) -> ApprovalRequest:
        async with self._lock:
            req = self._items.get(approval_id)
            if req is None:
                raise ApprovalNotFound(approval_id)
            return replace(req)

    async def list_pending(self) -> list[ApprovalRequest]:
        async with self._lock:
            return [replace(r) for r in self._items.values() if r.status == "pending"]

    async def decide(self, approval_id: str, approver_id: str, approve: bool) -> ApprovalRequest:
        """Atomically move a pending request to approved/rejected."""
        async with self._lock:
            req = self._items.get(approval_id)
            if req is None:
                raise ApprovalNotFound(approval_id)
            if req.status != "pending":
                raise ApprovalAlreadyDecided(approval_id)
            req.status = "approved" if approve else "rejected"
            req.decided_by = approver_id
            req.decided_at = _now()
            return replace(req)

    def reset(self) -> None:
        """Clear all requests and create a fresh lock (used by tests)."""
        self._items.clear()
        self._lock = asyncio.Lock()


approval_store = ApprovalStore()
