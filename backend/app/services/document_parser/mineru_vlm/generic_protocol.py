"""Prompt selection for general OpenAI-compatible multimodal models."""

from app.services.document_parser.mineru_vlm.prompts import (
    GENERIC_LAYOUT_USER_PROMPT,
    LAYOUT_SYSTEM_PROMPT,
    PROMPT_VERSION,
    RECOGNITION_SYSTEM_PROMPT,
    recognition_user_prompt,
)


class GenericJsonProtocol:
    name = "generic_json"
    prompt_version = PROMPT_VERSION
    layout_system_prompt = LAYOUT_SYSTEM_PROMPT
    layout_user_prompt = GENERIC_LAYOUT_USER_PROMPT
    recognition_system_prompt = RECOGNITION_SYSTEM_PROMPT

    @staticmethod
    def recognition_user_prompt(block_type: str) -> str:
        return recognition_user_prompt(block_type)
