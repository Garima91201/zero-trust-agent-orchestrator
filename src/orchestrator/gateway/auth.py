from datetime import datetime, timedelta, UTC
from jose import jwt
from passlib.context import CryptContext
from orchestrator.core.settings import settings

pwd_context = CryptContext(schemes=["bcrypt"])

def hash_password(plaintext: str) -> str:
    return pwd_context.hash(plaintext[:72])

def verify_password(plaintext: str, hashed: str) -> bool:
    return pwd_context.verify(plaintext[:72], hashed)

def create_jwt(user_id: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "role": role,
        "exp": datetime.now(UTC) + timedelta(
            minutes=settings.jwt_expiry_minutes
        ),
        "iat": datetime.now(UTC),
    }
    return jwt.encode(
        payload,
        settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )