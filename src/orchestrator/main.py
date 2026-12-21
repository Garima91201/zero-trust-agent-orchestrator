import uvicorn
from fastapi import FastAPI
from orchestrator.gateway.middleware import JWTMiddleware
from orchestrator.api.routes.auth import router as auth_router
from orchestrator.api.routes.agents import router as agent_router

app = FastAPI(title="Zero Trust Agent Orchestrator")

app.add_middleware(JWTMiddleware)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(agent_router, prefix="/api/v1")

@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}

if __name__ == "__main__":
    uvicorn.run(
        "orchestrator.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )