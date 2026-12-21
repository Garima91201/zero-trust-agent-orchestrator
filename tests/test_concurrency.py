"""Behaviour under concurrent load: 50 simultaneous requests."""
import asyncio
from collections import Counter

from orchestrator.orchestration.approvals import approval_store

RUN = "/api/v1/agents/run"


def _tamper(token: str) -> str:
    # Replace the middle of the signature so the bytes definitely change.
    head, payload, sig = token.split(".")
    mid = len(sig) // 2
    swapped = "B" if sig[mid] != "B" else "C"
    return f"{head}.{payload}.{sig[:mid]}{swapped}{sig[mid + 1:]}"


async def test_50_concurrent_mixed_requests(client, bearer, make_token, executed):
    admin = bearer(make_token(sub="admin-1", role="admin"))
    viewer = bearer(make_token(sub="viewer-1", role="viewer"))
    tampered = bearer(_tamper(make_token()))

    jobs = (
        [client.post(RUN, json={"tool": "database.read"}, headers=admin) for _ in range(20)]
        + [client.post(RUN, json={"tool": "database.write"}, headers=viewer) for _ in range(10)]
        + [client.post(RUN, json={"tool": "database.read"}) for _ in range(10)]
        + [client.post(RUN, json={"tool": "database.read"}, headers=tampered) for _ in range(10)]
    )
    responses = await asyncio.gather(*jobs)

    assert Counter(r.status_code for r in responses) == {200: 20, 403: 10, 401: 20}
    assert len(executed) == 20  # only the 20 authorised requests ran


async def test_50_concurrent_high_risk_requests_all_wait_for_approval(client, bearer, make_token, executed):
    admin = bearer(make_token(role="admin"))
    responses = await asyncio.gather(*(
        client.post(RUN, json={"tool": "file.delete"}, headers=admin) for _ in range(50)
    ))
    assert {r.status_code for r in responses} == {202}
    ids = {r.json()["approval_id"] for r in responses}
    assert len(ids) == 50           # no lost or duplicated requests
    assert executed == []           # nothing ran without a human decision


async def test_approval_store_keeps_every_entry_under_concurrent_writes():
    created = await asyncio.gather(*(
        approval_store.create(f"user-{i}", "admin", "database.write") for i in range(50)
    ))
    assert len({c.approval_id for c in created}) == 50
    assert len(await approval_store.list_pending()) == 50
