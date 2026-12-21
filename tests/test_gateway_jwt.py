"""JWT verification at the gateway: every request is checked, nothing is trusted."""
import base64
import json

from orchestrator.gateway.auth import create_jwt

URL = "/api/v1/agents/run"
BODY = {"tool": "database.read"}


def _b64(data: dict) -> str:
    raw = json.dumps(data, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


async def test_missing_token_is_rejected(client):
    r = await client.post(URL, json=BODY)
    assert r.status_code == 401
    assert r.json()["detail"] == "No token provided"


async def test_non_bearer_header_is_rejected(client):
    r = await client.post(URL, json=BODY, headers={"Authorization": "Basic abc123"})
    assert r.status_code == 401


async def test_garbage_token_is_rejected(client, bearer):
    r = await client.post(URL, json=BODY, headers=bearer("not.a.jwt"))
    assert r.status_code == 401


async def test_expired_token_is_rejected(client, bearer, make_token):
    r = await client.post(URL, json=BODY, headers=bearer(make_token(expires_in=-60)))
    assert r.status_code == 401
    assert r.json()["detail"] == "Token expired"


async def test_token_signed_with_wrong_secret_is_rejected(client, bearer, make_token):
    token = make_token(secret="a-completely-different-secret-0123456789")
    r = await client.post(URL, json=BODY, headers=bearer(token))
    assert r.status_code == 401


async def test_edited_payload_privilege_escalation_is_rejected(client, bearer, make_token, executed):
    """Viewer edits the role claim to admin without re-signing."""
    header, _payload, signature = make_token(sub="mallory", role="viewer").split(".")
    forged_payload = _b64({"sub": "mallory", "role": "admin", "exp": 4102444800})
    forged = f"{header}.{forged_payload}.{signature}"
    r = await client.post(URL, json={"tool": "database.write"}, headers=bearer(forged))
    assert r.status_code == 401
    assert executed == []


async def test_algorithm_outside_allow_list_is_rejected(client, bearer, make_token):
    token = make_token(algorithm="HS512")
    r = await client.post(URL, json=BODY, headers=bearer(token))
    assert r.status_code == 401


async def test_token_without_expiry_is_rejected(client, bearer, make_token):
    r = await client.post(URL, json=BODY, headers=bearer(make_token(drop=("exp",))))
    assert r.status_code == 401


async def test_token_without_role_claim_is_rejected(client, bearer, make_token):
    r = await client.post(URL, json=BODY, headers=bearer(make_token(drop=("role",))))
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid token claims"


async def test_token_without_subject_claim_is_rejected(client, bearer, make_token):
    r = await client.post(URL, json=BODY, headers=bearer(make_token(drop=("sub",))))
    assert r.status_code == 401


async def test_public_path_needs_no_token(client):
    r = await client.get("/health")
    assert r.status_code == 200


async def test_valid_token_is_accepted(client, bearer, make_token):
    r = await client.post(URL, json=BODY, headers=bearer(make_token(role="viewer")))
    assert r.status_code == 200


async def test_tokens_issued_by_create_jwt_are_accepted(client, bearer):
    token = create_jwt("alice", "operator")
    r = await client.post(URL, json={"tool": "api.call"}, headers=bearer(token))
    assert r.status_code == 200
