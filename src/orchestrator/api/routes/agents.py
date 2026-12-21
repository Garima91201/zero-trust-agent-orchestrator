from fastapi import APIRouter, HTTPException, Request, Response

from orchestrator.iam.registry import is_allowed
from orchestrator.iam.risk import APPROVER_ROLE, requires_approval
from orchestrator.orchestration.approvals import (
    ApprovalAlreadyDecided,
    ApprovalNotFound,
    approval_store,
)
from orchestrator.orchestration.scheduler import run_agent_task

router = APIRouter()


def _require_approver(claims: dict) -> None:
    if claims["role"] != APPROVER_ROLE:
        raise HTTPException(status_code=403, detail="Admin role required to review approvals")


@router.post("/agents/run")
async def run_agent(request: Request, response: Response) -> dict:
    user_claims = request.state.user_claims
    user_id = user_claims["user_id"]
    role = user_claims["role"]

    try:
        body = await request.json()
    except ValueError:  # includes json.JSONDecodeError and UnicodeDecodeError
        raise HTTPException(status_code=400, detail="Request body must be valid JSON")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object")

    tool_call = body.get("tool")
    if not isinstance(tool_call, str) or not tool_call:
        raise HTTPException(status_code=400, detail="tool field required")

    if not is_allowed(role, tool_call):
        raise HTTPException(status_code=403, detail="Tool not permitted for your role")

    # Human-in-the-Loop gate: high-risk tools wait for explicit approval.
    if requires_approval(tool_call):
        approval = await approval_store.create(user_id, role, tool_call)
        response.status_code = 202
        return {
            "status": "pending_approval",
            "approval_id": approval.approval_id,
            "tool": tool_call,
        }

    return await run_agent_task(user_id, role, tool_call)


@router.get("/agents/approvals")
async def list_pending_approvals(request: Request) -> dict:
    _require_approver(request.state.user_claims)
    pending = await approval_store.list_pending()
    return {"pending": [p.to_dict() for p in pending]}


@router.get("/agents/approvals/{approval_id}")
async def get_approval(approval_id: str, request: Request) -> dict:
    claims = request.state.user_claims
    try:
        approval = await approval_store.get(approval_id)
    except ApprovalNotFound:
        raise HTTPException(status_code=404, detail="Approval request not found")
    # Only the requester or an approver may look; others get 404, not 403,
    # so request IDs cannot be probed.
    if approval.requester_id != claims["user_id"] and claims["role"] != APPROVER_ROLE:
        raise HTTPException(status_code=404, detail="Approval request not found")
    return approval.to_dict()


async def _decide(approval_id: str, request: Request, approve: bool):
    claims = request.state.user_claims
    _require_approver(claims)
    try:
        return await approval_store.decide(approval_id, claims["user_id"], approve)
    except ApprovalNotFound:
        raise HTTPException(status_code=404, detail="Approval request not found")
    except ApprovalAlreadyDecided:
        raise HTTPException(status_code=409, detail="Approval request already decided")


@router.post("/agents/approvals/{approval_id}/approve")
async def approve_request(approval_id: str, request: Request) -> dict:
    approval = await _decide(approval_id, request, approve=True)
    # Execute only after the atomic pending -> approved transition succeeded,
    # so concurrent approvals can never run the tool twice.
    result = await run_agent_task(approval.requester_id, approval.requester_role, approval.tool)
    return {
        "approval_id": approval.approval_id,
        "status": approval.status,
        "decided_by": approval.decided_by,
        "result": result,
    }


@router.post("/agents/approvals/{approval_id}/reject")
async def reject_request(approval_id: str, request: Request) -> dict:
    approval = await _decide(approval_id, request, approve=False)
    return {
        "approval_id": approval.approval_id,
        "status": approval.status,
        "decided_by": approval.decided_by,
    }
