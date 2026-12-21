import asyncio
from orchestrator.core.settings import settings
from orchestrator.orchestration.rate_limiter import call_llm_with_backoff

semaphore = asyncio.Semaphore(settings.max_concurrent_agents)

async def run_agent_task(user_id: str, role: str, tool: str) -> dict:
    async with semaphore:
        print(f"{user_id}: slot acquired, starting agent")
        result = await call_llm_with_backoff(user_id, tool)
        print(f"{user_id}: agent complete")
        return {
            "user_id": user_id,
            "tool": tool,
            "result": result,
        }