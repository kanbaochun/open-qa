"""OpenAI-compatible two-stage VLM inference adapter."""

from __future__ import annotations

import asyncio
import base64
from io import BytesIO
import json
import logging
import re
import time
from typing import Any

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    RateLimitError,
)
from PIL import Image

from app.services.document_parser.base import ContentBlock
from app.services.document_parser.errors import (
    ModelOutputError,
    RetryableVlmError,
    VlmInferenceError,
)
from app.services.document_parser.mineru_vlm.blocks import (
    DISCARDED_BLOCK_TYPES,
    normalize_layout_blocks,
    sanitize_model_content,
)
from app.services.document_parser.mineru_vlm.mineru_protocol import build_protocol

logger = logging.getLogger(__name__)


def _strip_json_fence(value: str) -> str:
    text = value.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def parse_json_response(value: str) -> Any:
    text = _strip_json_fence(value)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        object_start = text.find("{")
        object_end = text.rfind("}")
        array_start = text.find("[")
        array_end = text.rfind("]")
        candidates = []
        if object_start >= 0 and object_end > object_start:
            candidates.append(text[object_start : object_end + 1])
        if array_start >= 0 and array_end > array_start:
            candidates.append(text[array_start : array_end + 1])
        for candidate in candidates:
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue
    raise ModelOutputError("VLM 未返回有效 JSON")


def image_to_data_url(image: Image.Image, *, quality: int = 90) -> str:
    buffer = BytesIO()
    converted = image.convert("RGB")
    try:
        converted.save(buffer, format="JPEG", quality=quality, optimize=True)
    finally:
        converted.close()
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def crop_block_image(image: Image.Image, block: ContentBlock) -> Image.Image:
    x0, y0, x1, y1 = block.bbox
    return image.crop((int(x0), int(y0), int(x1 + 0.999), int(y1 + 0.999)))


class OpenAiVlmInferenceAdapter:
    def __init__(
        self,
        *,
        protocol: str,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float,
        max_retries: int,
        concurrency: int,
        image_analysis: bool,
        table_enable: bool,
        formula_enable: bool,
        client: Any | None = None,
    ) -> None:
        self.protocol = build_protocol(protocol)
        self.model = model
        self.timeout_seconds = max(1.0, timeout_seconds)
        self.max_retries = max(0, max_retries)
        self.image_analysis = image_analysis
        self.table_enable = table_enable
        self.formula_enable = formula_enable
        self._semaphore = asyncio.Semaphore(max(1, concurrency))
        self._client = client or AsyncOpenAI(
            api_key=api_key or "not-set",
            base_url=base_url,
            timeout=self.timeout_seconds,
            max_retries=0,
        )
        self.metrics: list[dict[str, Any]] = []

    @staticmethod
    def _response_text(response: Any) -> str:
        try:
            return response.choices[0].message.content or ""
        except (AttributeError, IndexError, TypeError) as exc:
            raise ModelOutputError("VLM 响应缺少 choices[0].message.content") from exc

    @staticmethod
    def _response_metadata(response: Any, elapsed: float, retries: int) -> dict[str, Any]:
        usage = getattr(response, "usage", None)
        if hasattr(usage, "model_dump"):
            usage = usage.model_dump()
        elif not isinstance(usage, dict):
            usage = None
        return {
            "request_id": str(getattr(response, "id", "") or "")[:200],
            "elapsed_seconds": round(elapsed, 3),
            "retries": retries,
            "usage": usage,
        }

    async def _completion(self, messages: list[dict[str, Any]]) -> Any:
        started = time.monotonic()
        for attempt in range(self.max_retries + 1):
            try:
                async with self._semaphore:
                    response = await asyncio.wait_for(
                        self._client.chat.completions.create(
                            model=self.model,
                            messages=messages,
                            temperature=0,
                            response_format={"type": "json_object"},
                            extra_body={
                                "chat_template_kwargs": {"enable_thinking": False},
                            },
                        ),
                        timeout=self.timeout_seconds + 5,
                    )
                self.metrics.append(
                    self._response_metadata(response, time.monotonic() - started, attempt)
                )
                return response
            except (APIConnectionError, APITimeoutError, RateLimitError, asyncio.TimeoutError) as exc:
                if attempt >= self.max_retries:
                    raise RetryableVlmError(f"VLM 服务暂时不可用: {exc}") from exc
            except APIStatusError as exc:
                if exc.status_code == 429 or exc.status_code >= 500:
                    if attempt >= self.max_retries:
                        raise RetryableVlmError(f"VLM 服务返回 HTTP {exc.status_code}") from exc
                else:
                    raise VlmInferenceError(f"VLM 服务返回 HTTP {exc.status_code}: {exc}") from exc
            except ModelOutputError:
                raise
            except Exception as exc:
                raise VlmInferenceError(f"VLM 调用失败: {exc}") from exc
            await asyncio.sleep(min(2**attempt, 4))
        raise RetryableVlmError("VLM 调用重试耗尽")

    async def _request_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        image: Image.Image,
    ) -> Any:
        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": image_to_data_url(image)},
                    },
                ],
            },
        ]
        last_error: ModelOutputError | None = None
        for attempt in range(self.max_retries + 1):
            response = await self._completion(messages)
            try:
                return parse_json_response(self._response_text(response))
            except ModelOutputError as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    raise
        raise last_error or ModelOutputError("VLM JSON 解析失败")

    async def _recognize_block(self, page_image: Image.Image, block: ContentBlock) -> None:
        if block.type in DISCARDED_BLOCK_TYPES:
            block.content = None
            return
        if block.type in {"image", "chart"} and not self.image_analysis:
            block.content = None
            return
        if block.type == "table" and not self.table_enable:
            block.content = None
            return
        if block.type == "equation" and not self.formula_enable:
            block.content = None
            return

        cropped = crop_block_image(page_image, block)
        try:
            payload = await self._request_json(
                system_prompt=self.protocol.recognition_system_prompt,
                user_prompt=self.protocol.recognition_user_prompt(block.type),
                image=cropped,
            )
        finally:
            cropped.close()
        if not isinstance(payload, dict):
            raise ModelOutputError("VLM 区域识别结果不是 JSON 对象")
        block.content = sanitize_model_content(payload.get("content"), block.type)
        response_metadata = payload.get("metadata")
        if isinstance(response_metadata, dict):
            for key in ("language", "truncated", "merge_with_previous", "table_signature", "continuation"):
                value = response_metadata.get(key)
                if isinstance(value, (str, int, float, bool, type(None))):
                    block.metadata[key] = value

    async def analyze_page(
        self,
        page_image: Image.Image,
        *,
        page_index: int,
    ) -> list[ContentBlock]:
        layout_payload = await self._request_json(
            system_prompt=self.protocol.layout_system_prompt,
            user_prompt=self.protocol.layout_user_prompt,
            image=page_image,
        )
        blocks = normalize_layout_blocks(
            layout_payload,
            page_index,
            page_image.width,
            page_image.height,
        )
        if not blocks:
            raise ModelOutputError(f"VLM 第 {page_index + 1} 页没有返回有效版面块")
        await asyncio.gather(*(self._recognize_block(page_image, block) for block in blocks))
        return blocks
