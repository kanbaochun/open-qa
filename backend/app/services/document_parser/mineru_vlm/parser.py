"""Embedded MinerU-inspired VLM parser orchestration."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
import hashlib
import logging
from pathlib import Path
import time
from typing import Any

from app.config import settings
from app.services.document_parser.base import ParsedAsset, ParsedDocument, ParsedPage
from app.services.document_parser.errors import ModelOutputError, UnsupportedDocumentError
from app.services.document_parser.mineru_vlm.assets import AssetExtractor
from app.services.document_parser.mineru_vlm.inference import OpenAiVlmInferenceAdapter
from app.services.document_parser.mineru_vlm.markdown import render_document_markdown
from app.services.document_parser.mineru_vlm.pdf_renderer import PdfPageRenderer, RenderedPage
from app.services.document_parser.mineru_vlm.postprocess import process_document_pages

logger = logging.getLogger(__name__)

PARSER_VERSION = "openqa-mineru-vlm-1"
SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".webp",
    ".tif",
    ".tiff",
    ".gif",
}


class MineruVlmParser:
    def __init__(
        self,
        *,
        renderer: PdfPageRenderer,
        inference: OpenAiVlmInferenceAdapter,
        image_prefix: str,
        store_middle_json: bool = False,
        skip_failed_pages: bool = False,
        asset_uploader=None,
    ) -> None:
        self.renderer = renderer
        self.inference = inference
        self.image_prefix = image_prefix.strip("/")
        self.store_middle_json = store_middle_json
        self.skip_failed_pages = skip_failed_pages
        self.asset_uploader = asset_uploader

    @classmethod
    def from_settings(cls) -> "MineruVlmParser":
        base_url = settings.DOCUMENT_VLM_BASE_URL.strip() or settings.LLM_MULTIMODAL_BASE_URL.strip()
        api_key = settings.DOCUMENT_VLM_API_KEY.strip() or settings.LLM_MULTIMODAL_API_KEY.strip()
        model = settings.DOCUMENT_VLM_MODEL.strip() or settings.LLM_MULTIMODAL_MODEL.strip()
        if not base_url:
            raise ValueError("DOCUMENT_VLM_BASE_URL 和 LLM_MULTIMODAL_BASE_URL 均为空")
        if not model:
            raise ValueError("DOCUMENT_VLM_MODEL 和 LLM_MULTIMODAL_MODEL 均为空")
        renderer = PdfPageRenderer(
            dpi=settings.DOCUMENT_VLM_RENDER_DPI,
            page_window=settings.DOCUMENT_VLM_PAGE_WINDOW,
            max_pages=settings.DOCUMENT_VLM_MAX_PAGES,
            max_file_mb=settings.DOCUMENT_VLM_MAX_FILE_MB,
            max_page_pixels=settings.DOCUMENT_VLM_MAX_PAGE_PIXELS,
            max_total_pixels=settings.DOCUMENT_VLM_MAX_TOTAL_PIXELS,
            render_timeout_seconds=settings.DOCUMENT_VLM_RENDER_TIMEOUT_SECONDS,
        )
        inference = OpenAiVlmInferenceAdapter(
            protocol=settings.DOCUMENT_VLM_PROTOCOL,
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout_seconds=settings.DOCUMENT_VLM_TIMEOUT_SECONDS,
            max_retries=settings.DOCUMENT_VLM_MAX_RETRIES,
            concurrency=settings.DOCUMENT_VLM_CONCURRENCY,
            image_analysis=settings.DOCUMENT_VLM_IMAGE_ANALYSIS,
            table_enable=settings.DOCUMENT_VLM_TABLE_ENABLE,
            formula_enable=settings.DOCUMENT_VLM_FORMULA_ENABLE,
        )
        return cls(
            renderer=renderer,
            inference=inference,
            image_prefix=settings.MINIO_IMAGE_PREFIX,
            store_middle_json=settings.DOCUMENT_VLM_STORE_MIDDLE_JSON,
            skip_failed_pages=settings.DOCUMENT_VLM_SKIP_FAILED_PAGES,
        )

    async def _analyze_rendered_page(
        self,
        rendered: RenderedPage,
        assets: AssetExtractor,
    ) -> tuple[ParsedPage, list[ParsedAsset]]:
        blocks = await self.inference.analyze_page(
            rendered.image,
            page_index=rendered.page_index,
        )
        parsed_assets = await assets.extract_page_assets(rendered.image, blocks)
        return (
            ParsedPage(
                page_index=rendered.page_index,
                width=rendered.width,
                height=rendered.height,
                blocks=blocks,
            ),
            parsed_assets,
        )

    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise UnsupportedDocumentError(f"MinerU VLM 不支持该文件类型: {suffix}")

        started = time.monotonic()
        source_hash = hashlib.sha256(content).hexdigest()
        folder = f"{self.image_prefix}/vlm/{source_hash[:20]}"
        assets = (
            AssetExtractor(folder=folder, uploader=self.asset_uploader)
            if self.asset_uploader is not None
            else AssetExtractor(folder=folder)
        )
        pages: list[ParsedPage] = []
        parsed_assets: list[ParsedAsset] = []
        page_errors: list[dict[str, Any]] = []

        async with self.renderer.windows(content, filename) as windows:
            async for rendered_pages in windows:
                results = await asyncio.gather(
                    *(self._analyze_rendered_page(page, assets) for page in rendered_pages),
                    return_exceptions=True,
                )
                for rendered, result in zip(rendered_pages, results):
                    if isinstance(result, BaseException):
                        if isinstance(result, asyncio.CancelledError):
                            raise result
                        page_errors.append(
                            {
                                "page_index": rendered.page_index,
                                "error_type": type(result).__name__,
                                "message": str(result)[:500],
                            }
                        )
                        if not self.skip_failed_pages:
                            raise result
                        logger.warning(
                            "Skipping failed VLM page: filename=%s page=%s error=%s",
                            filename,
                            rendered.page_index + 1,
                            type(result).__name__,
                        )
                        continue
                    page, page_assets = result
                    pages.append(page)
                    parsed_assets.extend(page_assets)

        processed_pages = process_document_pages(pages)
        markdown = render_document_markdown(processed_pages)
        if not markdown:
            raise ModelOutputError("MinerU VLM 未生成有效 Markdown")

        metadata: dict[str, Any] = {
            "protocol": self.inference.protocol.name,
            "prompt_version": self.inference.protocol.prompt_version,
            "source_sha256": source_hash,
            "page_count": len(processed_pages),
            "asset_count": len(parsed_assets),
            "page_errors": page_errors,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "requests": self.inference.metrics,
        }
        if self.store_middle_json:
            metadata["middle_json"] = {
                "pages": [asdict(page) for page in processed_pages],
                "assets": [asdict(asset) for asset in parsed_assets],
            }
        return ParsedDocument(
            markdown=markdown,
            pages=processed_pages,
            assets=parsed_assets,
            parser="mineru_vlm",
            parser_version=PARSER_VERSION,
            model=self.inference.model,
            metadata=metadata,
        )
