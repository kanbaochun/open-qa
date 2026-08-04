"""Parser-neutral document structures used by ingestion."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol


@dataclass
class ContentBlock:
    type: str
    bbox: tuple[float, float, float, float]
    content: str | None
    angle: int
    order: int
    page_index: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedPage:
    page_index: int
    width: int
    height: int
    blocks: list[ContentBlock]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedAsset:
    page_index: int
    block_type: str
    bbox: tuple[float, float, float, float]
    url: str
    object_name: str | None = None
    content_hash: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedDocument:
    markdown: str
    pages: list[ParsedPage]
    assets: list[ParsedAsset]
    parser: str
    parser_version: str
    model: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_middle_json(self) -> dict[str, Any]:
        return {
            "parser": self.parser,
            "parser_version": self.parser_version,
            "model": self.model,
            "metadata": self.metadata,
            "pages": [asdict(page) for page in self.pages],
            "assets": [asdict(asset) for asset in self.assets],
        }


class DocumentParser(Protocol):
    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        """Parse source bytes without writing document/chunk database rows."""
