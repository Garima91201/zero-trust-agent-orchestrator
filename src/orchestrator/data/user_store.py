import json
import asyncio
from pathlib import Path
from orchestrator.gateway.auth import hash_password

DATA_FILE = Path("data/users.json")
_lock = asyncio.Lock()

def _read() -> dict:
    if not DATA_FILE.exists():
        return {}
    return json.loads(DATA_FILE.read_text())

def _write(data: dict) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(data, indent=2))

async def get_user(email: str) -> dict | None:
    users = await asyncio.to_thread(_read)
    return users.get(email)

async def create_user(email: str, password: str, role: str) -> dict:
    async with _lock:
        users = await asyncio.to_thread(_read)
        if email in users:
            raise ValueError("Email already registered")
        users[email] = {
            "email": email,
            "hashed_password": hash_password(password),
            "role": role,
        }
        await asyncio.to_thread(_write, users)
        return {"email": email, "role": role}