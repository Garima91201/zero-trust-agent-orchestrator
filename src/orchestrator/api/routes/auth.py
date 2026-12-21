from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from orchestrator.data.user_store import get_user, create_user
from orchestrator.gateway.auth import verify_password, create_jwt

router = APIRouter()

class RegisterRequest(BaseModel):
    email: str
    password: str
    role: str = "viewer"

class LoginRequest(BaseModel):
    email: str
    password: str

@router.post("/auth/register")
async def register(body: RegisterRequest) -> dict:
    try:
        user = await create_user(body.email, body.password, body.role)
        return {"message": "User created", "email": user["email"]}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/auth/login")
async def login(body: LoginRequest) -> dict:
    user = await get_user(body.email)

    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not verify_password(body.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_jwt(user_id=body.email, role=user["role"])
    return {"access_token": token, "token_type": "bearer"}