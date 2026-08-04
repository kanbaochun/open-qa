"""Configuration-driven parser selection with explicit safe fallback."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging
from pathlib import Path

from app.config import settings
from app.services.document_parser.base import ParsedDocument
from app.services.document_parser.errors import RetryableVlmError, UnreadablePdfError
from app.services.document_parser.mineru_vlm.parser import MineruVlmParser, SUPPORTED_EXTENSIONS
from app.services.document_parser.readable_pdf.parser import ReadablePdfParser

logger = logging.getLogger(__name__)
LegacyParser = Callable[[bytes, str], Awaitable[str]]


class ParserRegistry:
    def __init__(self, mineru_factory=None, readable_pdf_factory=None) -> None:
        self._mineru_factory = mineru_factory or MineruVlmParser.from_settings
        self._readable_pdf_factory = readable_pdf_factory or ReadablePdfParser.from_settings

    @staticmethod
    async def _legacy(content: bytes, filename: str, parser: LegacyParser) -> ParsedDocument:
        markdown = await parser(content, filename)
        return ParsedDocument(
            markdown=markdown,
            pages=[],
            assets=[],
            parser="legacy",
            parser_version="existing",
            model="",
            metadata={"engine": "legacy"},
        )

    async def parse(
        self,
        content: bytes,
        filename: str,
        *,
        legacy_parser: LegacyParser,
        engine: str | None = None,
    ) -> ParsedDocument:
        selected = (engine or settings.DOCUMENT_PARSE_ENGINE or "readable_pdf").strip().lower()
        suffix = Path(filename).suffix.lower()
        if selected in {"markitdown", "auto", "legacy"}:
            return await self._legacy(content, filename, legacy_parser)
        if selected in {"readable_pdf", "pdf_text"}:
            if suffix != ".pdf":
                return await self._legacy(content, filename, legacy_parser)
            try:
                return await self._readable_pdf_factory().parse(content, filename)
            except UnreadablePdfError as exc:
                fallback = (settings.DOCUMENT_READABLE_PDF_FALLBACK or "none").strip().lower()
                if fallback in {"markitdown", "legacy"}:
                    parsed = await self._legacy(content, filename, legacy_parser)
                elif fallback == "mineru_vlm":
                    parsed = await self._parse_mineru(content, filename, legacy_parser)
                else:
                    raise
                parsed.metadata.update(
                    {
                        "initial_engine": "readable_pdf",
                        "routed_engine": fallback,
                        "routing_reason": type(exc).__name__,
                    }
                )
                logger.info(
                    "Readable PDF text layer unavailable; routed to fallback: filename=%s fallback=%s",
                    filename,
                    fallback,
                )
                return parsed
        if suffix not in SUPPORTED_EXTENSIONS:
            return await self._legacy(content, filename, legacy_parser)
        if selected != "mineru_vlm":
            raise ValueError(f"不支持的文档解析引擎: {selected}")

        return await self._parse_mineru(content, filename, legacy_parser)

    async def _parse_mineru(
        self,
        content: bytes,
        filename: str,
        legacy_parser: LegacyParser,
    ) -> ParsedDocument:
        parser = self._mineru_factory()
        try:
            return await parser.parse(content, filename)
        except RetryableVlmError as exc:
            fallback = (settings.DOCUMENT_VLM_FALLBACK or "none").strip().lower()
            if fallback not in {"markitdown", "legacy"}:
                raise
            logger.warning(
                "MinerU VLM unavailable; falling back to legacy parser: filename=%s error=%s",
                filename,
                type(exc).__name__,
            )
            parsed = await self._legacy(content, filename, legacy_parser)
            parsed.metadata.update(
                {
                    "requested_engine": "mineru_vlm",
                    "fallback": "markitdown",
                    "fallback_reason": type(exc).__name__,
                }
            )
            return parsed
