import asyncio
from groq import AsyncGroq
from orchestrator.core.settings import settings

client = AsyncGroq(api_key=settings.groq_api_key.get_secret_value())

async def call_llm_with_backoff(user_id: str, tool: str) -> str:
    max_retries = 4
    wait_time = 1

    for attempt in range(max_retries):
        try:
            response = await client.chat.completions.create(
                model="openai/gpt-oss-20b", 
                messages=[
                    {
                        "role": "user",
                        "content": f"You are an agent. Execute this tool: {tool}. "
                                   f"Respond in one sentence describing what you did."
                    }
                ],
                max_tokens=100,
            )
            return response.choices[0].message.content

        except Exception as e:
            if attempt == max_retries - 1:
                raise
            print(f"{user_id}: attempt {attempt + 1} failed — "
                  f"retrying in {wait_time}s. Error: {e}")
            await asyncio.sleep(wait_time)
            wait_time *= 2