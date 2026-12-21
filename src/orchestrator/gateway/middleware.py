import json
from jose import jwt, JWTError, ExpiredSignatureError
from orchestrator.core.settings import settings

PUBLIC_PATHS = {"/api/v1/auth/login", "/api/v1/auth/register", "/health"}

class JWTMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        if path in PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return

        token = self._extract_token(scope)

        if token is None:
            await self._send_error(send, 401, "No token provided")
            return

        try:
            payload = jwt.decode(
                token,
                settings.jwt_secret.get_secret_value(),
                algorithms=[settings.jwt_algorithm],
                options={"require_exp": True},
            )
        except ExpiredSignatureError:
            await self._send_error(send, 401, "Token expired")
            return
        except JWTError:
            await self._send_error(send, 401, "Invalid token")
            return

        sub = payload.get("sub")
        role = payload.get("role")
        if not isinstance(sub, str) or not sub or not isinstance(role, str) or not role:
            await self._send_error(send, 401, "Invalid token claims")
            return

        if "state" not in scope:
            scope["state"] = {}

        scope["state"]["user_claims"] = {
            "user_id": sub,
            "role": role,
        }

        await self.app(scope, receive, send)

    def _extract_token(self, scope) -> str | None:
        headers = dict(scope.get("headers", []))
        auth = headers.get(b"authorization", b"").decode("latin-1")
        if auth.startswith("Bearer "):
            return auth[7:]
        return None

    async def _send_error(self, send, status: int, detail: str):
        body = json.dumps({"detail": detail}).encode()
        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        })
        await send({
            "type": "http.response.body",
            "body": body,
            "more_body": False,
        })
