"""Human-in-the-Loop approval gate for high-risk tools."""
import asyncio

import pytest

RUN = "/api/v1/agents/run"
APPROVALS = "/api/v1/agents/approvals"


async def _request_high_risk(client, bearer, make_token, tool="database.write", sub="agent-admin"):
    r = await client.post(RUN, json={"tool": tool}, headers=bearer(make_token(sub=sub, role="admin")))
    assert r.status_code == 202
    return r.json()["approval_id"]


async def test_high_risk_tool_is_held_not_executed(client, bearer, make_token, executed):
    r = await client.post(RUN, json={"tool": "database.write"}, headers=bearer(make_token()))
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "pending_approval"
    assert body["approval_id"]
    assert executed == []


async def test_low_risk_tool_runs_immediately(client, bearer, make_token, executed):
    r = await client.post(RUN, json={"tool": "database.read"}, headers=bearer(make_token()))
    assert r.status_code == 200
    assert len(executed) == 1


async def test_approve_executes_tool_exactly_once(client, bearer, make_token, executed):
    approval_id = await _request_high_risk(client, bearer, make_token, tool="file.delete")
    r = await client.post(f"{APPROVALS}/{approval_id}/approve",
                          headers=bearer(make_token(sub="human-admin", role="admin")))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "approved"
    assert body["decided_by"] == "human-admin"
    assert executed == [("agent-admin", "admin", "file.delete")]


async def test_reject_does_not_execute(client, bearer, make_token, executed):
    approval_id = await _request_high_risk(client, bearer, make_token)
    r = await client.post(f"{APPROVALS}/{approval_id}/reject",
                          headers=bearer(make_token(sub="human-admin", role="admin")))
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"
    assert executed == []


@pytest.mark.parametrize("role", ["operator", "viewer"])
async def test_non_admin_cannot_approve(client, bearer, make_token, executed, role):
    approval_id = await _request_high_risk(client, bearer, make_token)
    r = await client.post(f"{APPROVALS}/{approval_id}/approve",
                          headers=bearer(make_token(sub="eve", role=role)))
    assert r.status_code == 403
    assert executed == []
    status = await client.get(f"{APPROVALS}/{approval_id}", headers=bearer(make_token()))
    assert status.json()["status"] == "pending"


async def test_non_admin_cannot_reject(client, bearer, make_token):
    approval_id = await _request_high_risk(client, bearer, make_token)
    r = await client.post(f"{APPROVALS}/{approval_id}/reject",
                          headers=bearer(make_token(sub="eve", role="operator")))
    assert r.status_code == 403


async def test_unknown_approval_id_returns_404(client, bearer, make_token):
    r = await client.post(f"{APPROVALS}/does-not-exist/approve", headers=bearer(make_token()))
    assert r.status_code == 404


async def test_request_cannot_be_decided_twice(client, bearer, make_token, executed):
    approval_id = await _request_high_risk(client, bearer, make_token)
    admin = bearer(make_token(sub="human-admin", role="admin"))
    assert (await client.post(f"{APPROVALS}/{approval_id}/approve", headers=admin)).status_code == 200
    assert (await client.post(f"{APPROVALS}/{approval_id}/reject", headers=admin)).status_code == 409
    assert (await client.post(f"{APPROVALS}/{approval_id}/approve", headers=admin)).status_code == 409
    assert len(executed) == 1


async def test_concurrent_approvals_execute_exactly_once(client, bearer, make_token, executed):
    approval_id = await _request_high_risk(client, bearer, make_token)
    admin = bearer(make_token(sub="human-admin", role="admin"))
    responses = await asyncio.gather(*(
        client.post(f"{APPROVALS}/{approval_id}/approve", headers=admin) for _ in range(20)
    ))
    codes = sorted(r.status_code for r in responses)
    assert codes == [200] + [409] * 19
    assert len(executed) == 1


async def test_requester_can_poll_own_request(client, bearer, make_token):
    approval_id = await _request_high_risk(client, bearer, make_token, sub="agent-admin")
    r = await client.get(f"{APPROVALS}/{approval_id}",
                         headers=bearer(make_token(sub="agent-admin", role="admin")))
    assert r.status_code == 200
    assert r.json()["status"] == "pending"


async def test_other_users_cannot_see_the_request(client, bearer, make_token):
    approval_id = await _request_high_risk(client, bearer, make_token, sub="agent-admin")
    r = await client.get(f"{APPROVALS}/{approval_id}",
                         headers=bearer(make_token(sub="eve", role="operator")))
    assert r.status_code == 404


async def test_only_admin_can_list_pending(client, bearer, make_token):
    await _request_high_risk(client, bearer, make_token)
    denied = await client.get(APPROVALS, headers=bearer(make_token(sub="eve", role="operator")))
    assert denied.status_code == 403
    allowed = await client.get(APPROVALS, headers=bearer(make_token(sub="human-admin", role="admin")))
    assert allowed.status_code == 200
    assert len(allowed.json()["pending"]) == 1


async def test_decided_requests_leave_the_pending_list(client, bearer, make_token):
    approval_id = await _request_high_risk(client, bearer, make_token)
    admin = bearer(make_token(sub="human-admin", role="admin"))
    await client.post(f"{APPROVALS}/{approval_id}/reject", headers=admin)
    r = await client.get(APPROVALS, headers=admin)
    assert r.json()["pending"] == []


async def test_operator_cannot_create_an_approval_request(client, bearer, make_token, executed):
    r = await client.post(RUN, json={"tool": "file.delete"},
                          headers=bearer(make_token(sub="op-1", role="operator")))
    assert r.status_code == 403
    admin = bearer(make_token(sub="human-admin", role="admin"))
    pending = await client.get(APPROVALS, headers=admin)
    assert pending.json()["pending"] == []
    assert executed == []
