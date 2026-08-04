"""Embedded MinerU-inspired VLM parsing implementation.

This package does not import or run the upstream ``mineru`` package. It keeps
rendering, inference orchestration, normalization, assets, and Markdown output
inside open-qa while using an OpenAI-compatible multimodal model endpoint.
"""

from app.services.document_parser.mineru_vlm.parser import MineruVlmParser

__all__ = ["MineruVlmParser"]
