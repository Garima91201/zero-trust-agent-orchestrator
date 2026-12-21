"""Deny-by-default role-based access control."""
import pytest

from orchestrator.iam.registry import is_allowed

URL = "/api/v1/agents/run"

# role -> tool -> expected status. 403 = denied, 202 = held for human approval.
EXPECTED = {
    ("viewer", "database.read"): 200,
    ("viewer", "database.write"): 403,
    ("viewer", "file.read"): 200,
    ("viewer", "file.delete"): 403,
    ("viewer", "api.call"): 403,
    ("operator", "database.read"): 200,
    ("operator", "database.write"): 403,
    ("operator", "file.read"): 200,
    ("operator", "file.delete"): 403,
    ("operator", "api.call"): 200,
    ("admin", "database.read"): 200,
    ("admin", "database.write"): 202,
    ("admin", "file.read"): 200,
    ("admin", "file.delete"): 202,
    ("admin", "api.call"): 200,
}


@pytest.mark.parametrize("role,tool,status", [(r, t, s) for (r, t), s in EXPECTED.items()])
async def test_role_tool_matrix(client, bearer, make_token, role, tool, status):
    r = await client.post(URL, json={"tool": tool}, headers=bearer(make_token(role=role)))
    assert r.status_code == status


def test_unknown_role_is_denied_everything():
    assert not is_allowed("intern", "database.read")


def test_role_names_are_case_sensitive():
    assert not is_allowed("Admin", "database.read")


def test_unknown_tool_is_denied_even_for_admin():
    assert not is_allowed("admin", "system.shutdown")


def test_empty_role_is_denied():
    assert not is_allowed("", "database.read")


async def test_forbidden_tool_is_never_executed(client, bearer, make_token, executed):
    await client.post(URL, json={"tool": "file.delete"}, headers=bearer(make_token(role="operator")))
    assert executed == []


async def test_missing_tool_field_returns_400(client, bearer, make_token):
    r = await client.post(URL, json={}, headers=bearer(make_token()))
    assert r.status_code == 400


async def test_malformed_json_returns_400(client, bearer, make_token):
    headers = {**bearer(make_token()), "Content-Type": "application/json"}
    r = await client.post(URL, content=b"{not json", headers=headers)
    assert r.status_code == 400


async def test_non_object_json_returns_400(client, bearer, make_token):
    r = await client.post(URL, json=["database.read"], headers=bearer(make_token()))
    assert r.status_code == 400


async def test_non_string_tool_returns_400(client, bearer, make_token):
    r = await client.post(URL, json={"tool": 42}, headers=bearer(make_token()))
    assert r.status_code == 400
