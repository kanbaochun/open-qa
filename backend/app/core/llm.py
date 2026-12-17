from collections.abc import AsyncGenerator
from typing import Any

from openai import AsyncOpenAI

from app.config import settings

llm_client = AsyncOpenAI(
    api_key=settings.LLM_TEXT_API_KEY or settings.LLM_API_KEY,
    base_url=settings.LLM_TEXT_BASE_URL or settings.LLM_BASE_URL,
)


async def create_chat_completion_with_retry(**kwargs: Any) -> Any:
    # 百炼 OpenAI 兼容接口要求此参数位于请求体顶层。
    kwargs["extra_body"] = {**(kwargs.get("extra_body") or {}), "enable_thinking": False}
    last_exc: Exception | None = None
    for attempt in range(1, settings.LLM_MAX_RETRIES + 1):
        try:
            return await llm_client.chat.completions.create(**kwargs)
        except Exception as exc:
            last_exc = exc
            if attempt >= settings.LLM_MAX_RETRIES:
                raise
    raise last_exc or RuntimeError("LLM call failed")


async def stream_chat(messages: list[dict[str, str]]) -> AsyncGenerator[str, None]:
    response = await create_chat_completion_with_retry(
        model=settings.LLM_TEXT_MODEL or settings.LLM_MODEL,
        messages=messages,
        stream=True,
    )
    async for chunk in response:
        delta = chunk.choices[0].delta
        if delta.content:
            yield delta.content


async def chat(messages: list[dict[str, str]]) -> str:
    response = await create_chat_completion_with_retry(
        model=settings.LLM_TEXT_MODEL or settings.LLM_MODEL,
        messages=messages,
        stream=False,
    )
    return response.choices[0].message.content or ""
