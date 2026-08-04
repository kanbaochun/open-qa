from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from PIL import Image
import pytest

from app.config import settings
from app.core.minio_storage import build_public_url
from app.services.document_parser.base import ContentBlock, ParsedDocument
from app.services.document_parser.errors import ModelOutputError, RetryableVlmError
from app.services.document_parser.mineru_vlm.blocks import (
    normalize_layout_blocks,
    sanitize_model_content,
)
from app.services.document_parser.mineru_vlm.inference import OpenAiVlmInferenceAdapter
from app.services.document_parser.mineru_vlm.markdown import render_document_markdown
from app.services.document_parser.mineru_vlm.parser import MineruVlmParser
from app.services.document_parser.mineru_vlm.pdf_renderer import PdfPageRenderer
from app.services.document_parser.base import ParsedPage
from app.services.document_parser.registry import ParserRegistry
from app.services.doc_service import parse_document, parse_document_content


def _png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (120, 80), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def test_normalize_layout_blocks_maps_coordinates_and_deduplicates():
    blocks = normalize_layout_blocks(
        {
            "coordinate_space": "normalized_1000",
            "blocks": [
                {"type": "unknown", "bbox": [-10, 100, 500, 300], "order": 2},
                {"type": "text", "bbox": [0, 100, 500, 300], "order": 1},
                {"type": "footer", "bbox": [0, 950, 1000, 1000], "angle": 45},
                {"type": "text", "bbox": [2, 2, 2, 2]},
            ],
        },
        page_index=0,
        page_width=2000,
        page_height=1000,
    )

    assert len(blocks) == 2
    by_type = {block.type: block for block in blocks}
    assert by_type["text"].bbox == (0.0, 100.0, 1000.0, 300.0)
    assert by_type["footer"].angle == 0


def test_markdown_renderer_marks_model_descriptions_and_uses_asset_urls():
    page = ParsedPage(
        page_index=0,
        width=100,
        height=100,
        blocks=[
            ContentBlock("title", (0, 0, 100, 20), "标题", 0, 0, 0, {"heading_level": 1}),
            ContentBlock("image", (0, 20, 100, 100), "一张折线图", 0, 1, 0, {"asset_url": "https://files.test/chart.png"}),
        ],
    )

    markdown = render_document_markdown([page])

    assert "# 标题" in markdown
    assert "![图片](https://files.test/chart.png)" in markdown
    assert "图片模型描述：一张折线图" in markdown
    assert "<!-- page:" not in markdown


def test_table_content_removes_active_html_and_unsafe_attributes():
    sanitized = sanitize_model_content(
        '<table onclick="alert(1)"><tr><td rowspan="2">值</td></tr></table><script>alert(2)</script>',
        "table",
    )

    assert sanitized == '<table><tr><td rowspan="2">值</td></tr></table>alert(2)'
    assert "onclick" not in sanitized
    assert "<script" not in sanitized


class _FakeCompletions:
    def __init__(self, responses: list[str]):
        self.responses = responses
        self.requests = []

    async def create(self, **kwargs):
        self.requests.append(kwargs)
        content = self.responses.pop(0)
        return SimpleNamespace(
            id=f"request-{len(self.requests)}",
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            usage=None,
        )


class _FakeClient:
    def __init__(self, responses: list[str]):
        self.completions = _FakeCompletions(responses)
        self.chat = SimpleNamespace(completions=self.completions)


async def test_two_stage_inference_sends_layout_then_recognition_requests():
    client = _FakeClient(
        [
            '{"coordinate_space":"normalized_1000","blocks":[{"type":"text","bbox":[0,0,1000,1000],"order":0}]}',
            '{"content":"识别正文","metadata":{"language":"zh"}}',
        ]
    )
    adapter = OpenAiVlmInferenceAdapter(
        protocol="generic_json",
        base_url="https://vlm.invalid/v1",
        api_key="test",
        model="fake-vlm",
        timeout_seconds=5,
        max_retries=0,
        concurrency=2,
        image_analysis=True,
        table_enable=True,
        formula_enable=True,
        client=client,
    )
    image = Image.new("RGB", (100, 80), "white")
    try:
        blocks = await adapter.analyze_page(image, page_index=0)
    finally:
        image.close()

    assert [block.content for block in blocks] == ["识别正文"]
    assert len(client.completions.requests) == 2
    assert client.completions.requests[0]["response_format"] == {"type": "json_object"}
    image_url = client.completions.requests[0]["messages"][1]["content"][1]["image_url"]["url"]
    assert image_url.startswith("data:image/jpeg;base64,")


class _FakeInference:
    model = "fake-vlm"
    protocol = SimpleNamespace(name="generic_json", prompt_version="test-v1")

    def __init__(self):
        self.metrics = []

    async def analyze_page(self, page_image, *, page_index: int):
        return [
            ContentBlock("text", (0, 0, 120, 30), "正文内容", 0, 0, page_index),
            ContentBlock("image", (10, 30, 110, 80), "示意图", 0, 1, page_index),
        ]


async def test_mineru_parser_image_to_markdown_with_minio_asset():
    uploads = []

    def fake_upload(content, extension, content_type, *, folder, filename, compact_name):
        uploads.append((content, extension, content_type, folder, filename, compact_name))
        return build_public_url(f"{folder}/{filename}")

    parser = MineruVlmParser(
        renderer=PdfPageRenderer(max_page_pixels=1_000_000),
        inference=_FakeInference(),
        image_prefix=settings.MINIO_IMAGE_PREFIX,
        asset_uploader=fake_upload,
    )

    parsed = await parser.parse(_png_bytes(), "sample.png")

    assert parsed.parser == "mineru_vlm"
    assert "正文内容" in parsed.markdown
    assert "图片模型描述：示意图" in parsed.markdown
    assert len(parsed.assets) == 1
    assert len(uploads) == 1
    assert uploads[0][3].startswith(f"{settings.MINIO_IMAGE_PREFIX}/vlm/")


async def test_pdfium_renderer_reads_pdf_in_bounded_windows():
    sample = Path(__file__).parent / "data" / "test.pdf"
    renderer = PdfPageRenderer(
        dpi=144,
        page_window=1,
        max_pages=10,
        max_page_pixels=2_000_000,
        max_total_pixels=10_000_000,
    )

    rendered_sizes = []
    async with renderer.windows(sample.read_bytes(), sample.name) as windows:
        async for pages in windows:
            assert len(pages) == 1
            rendered_sizes.append((pages[0].width, pages[0].height))

    assert rendered_sizes
    assert all(width > 0 and height > 0 for width, height in rendered_sizes)


async def test_registry_keeps_legacy_default():
    calls = []

    async def legacy(content: bytes, filename: str) -> str:
        calls.append((content, filename))
        return "legacy markdown"

    parsed = await ParserRegistry().parse(
        b"pdf",
        "sample.pdf",
        legacy_parser=legacy,
        engine="markitdown",
    )

    assert parsed.markdown == "legacy markdown"
    assert parsed.parser == "legacy"
    assert calls == [(b"pdf", "sample.pdf")]


async def test_doc_service_keeps_direct_text_behavior_in_default_engine(monkeypatch):
    monkeypatch.setattr(settings, "DOCUMENT_PARSE_ENGINE", "markitdown")

    markdown = await parse_document_content("# 原有内容".encode(), "sample.md")

    assert markdown == "# 原有内容"


async def test_doc_service_keeps_ofd_invoice_fast_path_in_mineru_mode():
    sample = Path(__file__).parent / "data" / "发票示例.ofd"

    parsed = await parse_document(sample.read_bytes(), sample.name, engine="mineru_vlm")

    assert parsed.parser == "ofd_invoice_xml"
    assert "发票号码" in parsed.markdown


async def test_registry_falls_back_only_for_retryable_vlm_errors(monkeypatch):
    class RetryableParser:
        async def parse(self, content: bytes, filename: str):
            raise RetryableVlmError("timeout")

    async def legacy(content: bytes, filename: str) -> str:
        return "fallback markdown"

    monkeypatch.setattr(settings, "DOCUMENT_VLM_FALLBACK", "markitdown")
    parsed = await ParserRegistry(mineru_factory=RetryableParser).parse(
        b"pdf",
        "sample.pdf",
        legacy_parser=legacy,
        engine="mineru_vlm",
    )

    assert parsed.markdown == "fallback markdown"
    assert parsed.metadata["fallback_reason"] == "RetryableVlmError"


async def test_registry_does_not_hide_invalid_model_output(monkeypatch):
    class InvalidParser:
        async def parse(self, content: bytes, filename: str) -> ParsedDocument:
            raise ModelOutputError("invalid layout")

    async def legacy(content: bytes, filename: str) -> str:
        return "must not be used"

    monkeypatch.setattr(settings, "DOCUMENT_VLM_FALLBACK", "markitdown")
    with pytest.raises(ModelOutputError, match="invalid layout"):
        await ParserRegistry(mineru_factory=InvalidParser).parse(
            b"pdf",
            "sample.pdf",
            legacy_parser=legacy,
            engine="mineru_vlm",
        )
