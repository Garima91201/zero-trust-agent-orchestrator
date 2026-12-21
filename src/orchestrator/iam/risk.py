"""Risk policy for the Human-in-the-Loop (HITL) approval gate.

Tools listed in HIGH_RISK_TOOLS are never executed on the first request.
They are parked as pending approval requests until a human with the
APPROVER_ROLE explicitly approves (or rejects) them.
"""

# State-mutating / destructive scopes that need explicit human sign-off.
HIGH_RISK_TOOLS: frozenset[str] = frozenset({"database.write", "file.delete"})

# Role allowed to review pending approvals.
APPROVER_ROLE = "admin"


def requires_approval(tool_call: str) -> bool:
    return tool_call in HIGH_RISK_TOOLS
