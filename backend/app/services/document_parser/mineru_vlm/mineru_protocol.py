"""MinerU-compatible two-stage prompt contract.

The orchestration follows MinerU's layout-then-recognition shape, but uses an
OpenAI-compatible endpoint and open-qa-owned JSON structures. It does not call
a MinerU HTTP service or import MinerU internal APIs.
"""

from app.services.document_parser.mineru_vlm.prompts import (
    LAYOUT_SYSTEM_PROMPT,
    MINERU_LAYOUT_USER_PROMPT,
    PROMPT_VERSION,
    RECOGNITION_SYSTEM_PROMPT,
    recognition_user_prompt,
)


class MineruTwoStepProtocol:
    name = "mineru_two_step"
    prompt_version = PROMPT_VERSION
    layout_system_prompt = LAYOUT_SYSTEM_PROMPT
    layout_user_prompt = MINERU_LAYOUT_USER_PROMPT
    recognition_system_prompt = RECOGNITION_SYSTEM_PROMPT

    @staticmethod
    def recognition_user_prompt(block_type: str) -> str:
        return recognition_user_prompt(block_type)


def build_protocol(name: str):
    normalized = (name or "mineru_two_step").strip().lower()
    if normalized == "mineru_two_step":
        return MineruTwoStepProtocol()
    if normalized == "generic_json":
        from app.services.document_parser.mineru_vlm.generic_protocol import GenericJsonProtocol

        return GenericJsonProtocol()
    raise ValueError(f"不支持的文档 VLM 协议: {name}")
