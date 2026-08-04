"""Crop VLM assets and upload them directly to the existing MinIO storage."""

from __future__ import annotations

import asyncio
import hashlib
from io import BytesIO
from typing import Callable

from PIL import Image

from app.core.minio_storage import object_name_from_public_url, upload_image_bytes
from app.services.document_parser.base import ContentBlock, ParsedAsset
from app.services.document_parser.mineru_vlm.blocks import ASSET_BLOCK_TYPES
from app.services.document_parser.mineru_vlm.inference import crop_block_image


class AssetExtractor:
    def __init__(
        self,
        *,
        folder: str,
        uploader: Callable[..., str] = upload_image_bytes,
    ) -> None:
        self.folder = folder.strip("/")
        self._uploader = uploader

    @staticmethod
    def _png_bytes(image: Image.Image) -> bytes:
        buffer = BytesIO()
        image.convert("RGB").save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()

    async def extract(self, page_image: Image.Image, block: ContentBlock) -> ParsedAsset | None:
        if block.type not in ASSET_BLOCK_TYPES:
            return None
        crop = crop_block_image(page_image, block)
        try:
            content = await asyncio.to_thread(self._png_bytes, crop)
        finally:
            crop.close()
        digest = hashlib.sha256(content).hexdigest()
        filename = f"p{block.page_index + 1:04d}-{block.type}-{digest[:16]}.png"
        url = await asyncio.to_thread(
            self._uploader,
            content,
            ".png",
            "image/png",
            folder=self.folder,
            filename=filename,
            compact_name=True,
        )
        block.metadata["asset_url"] = url
        return ParsedAsset(
            page_index=block.page_index,
            block_type=block.type,
            bbox=block.bbox,
            url=url,
            object_name=object_name_from_public_url(url),
            content_hash=digest,
        )

    async def extract_page_assets(
        self,
        page_image: Image.Image,
        blocks: list[ContentBlock],
    ) -> list[ParsedAsset]:
        results = await asyncio.gather(
            *(self.extract(page_image, block) for block in blocks if block.type in ASSET_BLOCK_TYPES)
        )
        return [item for item in results if item is not None]
