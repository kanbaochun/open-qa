from collections.abc import AsyncGenerator

from openai import AsyncOpenAI

from app.config import settings

llm_client = AsyncOpenAI(
    api_key=settings.LLM_API_KEY,
    base_url=settings.LLM_BASE_URL,
)


async def stream_chat(messages: list[dict[str, str]]) -> AsyncGenerator[str, None]:
    response = await llm_client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=messages,
        stream=True,
    )
    async for chunk in response:
        delta = chunk.choices[0].delta
        if delta.content:
            yield delta.content


async def chat(messages: list[dict[str, str]]) -> str:
    response = await llm_client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=messages,
        stream=False,
    )
    return response.choices[0].message.content or ""