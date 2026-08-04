"""Bounded PDFium/image rendering for VLM inference."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import threading
from typing import AsyncIterator

from PIL import Image, ImageOps

from app.services.document_parser.errors import DocumentLimitError, PdfRenderError

_pdfium_lock = threading.Lock()


@dataclass
class RenderedPage:
    page_index: int
    width: int
    height: int
    image: Image.Image


class PdfPageRenderer:
    def __init__(
        self,
        *,
        dpi: int = 200,
        page_window: int = 8,
        max_pages: int = 300,
        max_file_mb: int = 200,
        max_page_pixels: int = 25_000_000,
        max_total_pixels: int = 1_000_000_000,
        render_timeout_seconds: float = 60.0,
    ) -> None:
        self.dpi = min(220, max(72, dpi))
        self.page_window = max(1, page_window)
        self.max_pages = max(1, max_pages)
        self.max_file_bytes = max(1, max_file_mb) * 1024 * 1024
        self.max_page_pixels = max(1, max_page_pixels)
        self.max_total_pixels = max(1, max_total_pixels)
        self.render_timeout_seconds = max(1.0, render_timeout_seconds)

    def _validate_file_size(self, content: bytes) -> None:
        if len(content) > self.max_file_bytes:
            raise DocumentLimitError(
                f"文档大小超过 VLM 限制: {len(content) / 1024 / 1024:.1f}MB > "
                f"{self.max_file_bytes / 1024 / 1024:.0f}MB"
            )

    def _pdf_page_count(self, content: bytes) -> int:
        try:
            import pypdfium2 as pdfium

            with _pdfium_lock:
                document = pdfium.PdfDocument(content)
                try:
                    return len(document)
                finally:
                    document.close()
        except DocumentLimitError:
            raise
        except Exception as exc:
            raise PdfRenderError(f"PDFium 无法打开文档: {exc}") from exc

    @staticmethod
    def _resize_to_pixel_limit(image: Image.Image, max_pixels: int) -> Image.Image:
        pixels = image.width * image.height
        if pixels <= max_pixels:
            return image
        ratio = (max_pixels / pixels) ** 0.5
        size = (max(1, int(image.width * ratio)), max(1, int(image.height * ratio)))
        resized = image.resize(size, Image.Resampling.LANCZOS)
        image.close()
        return resized

    def _render_pdf_window(self, content: bytes, start: int, end: int) -> list[RenderedPage]:
        rendered: list[RenderedPage] = []
        try:
            import pypdfium2 as pdfium

            with _pdfium_lock:
                document = pdfium.PdfDocument(content)
                try:
                    for page_index in range(start, end):
                        page = document[page_index]
                        bitmap = None
                        source_image = None
                        try:
                            bitmap = page.render(scale=self.dpi / 72.0)
                            source_image = bitmap.to_pil()
                            image = source_image.convert("RGB")
                            image = self._resize_to_pixel_limit(image, self.max_page_pixels)
                            rendered.append(
                                RenderedPage(
                                    page_index=page_index,
                                    width=image.width,
                                    height=image.height,
                                    image=image,
                                )
                            )
                        finally:
                            if source_image is not None:
                                source_image.close()
                            if bitmap is not None:
                                close = getattr(bitmap, "close", None)
                                if callable(close):
                                    close()
                            close = getattr(page, "close", None)
                            if callable(close):
                                close()
                finally:
                    document.close()
            return rendered
        except Exception as exc:
            for rendered_page in rendered:
                rendered_page.image.close()
            raise PdfRenderError(f"PDF 页面渲染失败: {exc}") from exc

    def _render_image(self, content: bytes) -> list[RenderedPage]:
        try:
            with Image.open(BytesIO(content)) as source:
                transposed = ImageOps.exif_transpose(source)
                image = transposed.convert("RGB").copy()
            image = self._resize_to_pixel_limit(image, self.max_page_pixels)
            return [RenderedPage(0, image.width, image.height, image)]
        except Exception as exc:
            raise PdfRenderError(f"图片解码失败: {exc}") from exc

    async def page_count(self, content: bytes, filename: str) -> int:
        self._validate_file_size(content)
        if Path(filename).suffix.lower() == ".pdf":
            count = await asyncio.wait_for(
                asyncio.to_thread(self._pdf_page_count, content),
                timeout=self.render_timeout_seconds,
            )
        else:
            count = 1
        if count <= 0:
            raise PdfRenderError("文档没有可渲染页面")
        if count > self.max_pages:
            raise DocumentLimitError(f"文档页数超过 VLM 限制: {count} > {self.max_pages}")
        return count

    @asynccontextmanager
    async def windows(
        self,
        content: bytes,
        filename: str,
    ) -> AsyncIterator[AsyncIterator[list[RenderedPage]]]:
        page_count = await self.page_count(content, filename)
        suffix = Path(filename).suffix.lower()
        total_pixels = 0

        async def iterator() -> AsyncIterator[list[RenderedPage]]:
            nonlocal total_pixels
            for start in range(0, page_count, self.page_window):
                if suffix == ".pdf":
                    pages = await asyncio.wait_for(
                        asyncio.to_thread(
                            self._render_pdf_window,
                            content,
                            start,
                            min(start + self.page_window, page_count),
                        ),
                        timeout=self.render_timeout_seconds,
                    )
                else:
                    pages = await asyncio.wait_for(
                        asyncio.to_thread(self._render_image, content),
                        timeout=self.render_timeout_seconds,
                    )
                try:
                    total_pixels += sum(page.width * page.height for page in pages)
                    if total_pixels > self.max_total_pixels:
                        raise DocumentLimitError("文档渲染总像素数超过 VLM 限制")
                    yield pages
                finally:
                    for page in pages:
                        page.image.close()

        yield iterator()
