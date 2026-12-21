from orchestrator.iam.permissions import PERMISSIONS

def is_allowed(role: str, tool_call: str) -> bool:
    user_role = PERMISSIONS.get(role, set())
    return tool_call in user_role