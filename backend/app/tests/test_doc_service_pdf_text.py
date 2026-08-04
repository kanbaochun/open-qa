from io import BytesIO
import sys
from types import SimpleNamespace

from PIL import Image
from reportlab.pdfgen import canvas

from app.services import doc_service
from app.services.doc_service import (
    _extract_visible_pdf_image_bytes,
    _is_pdf_header_footer_bbox,
    _is_pdf_header_footer_item,
    _is_probably_invalid_extracted_pdf_image,
    _normalize_extracted_pdf_image_bytes,
    _normalize_pdf_text,
    _pdf_header_footer_margin,
    _upload_pdf_images,
)


async def test_legacy_pdf_markdown_does_not_add_page_number_heading(monkeypatch):
    source = BytesIO()
    document = canvas.Canvas(source, pagesize=(400, 600))
    document.drawString(40, 540, "Readable PDF text without generated page number headings.")
    document.showPage()
    document.save()
    monkeypatch.setattr(doc_service.settings, "DOCUMENT_PARSE_EXTRACT_PDF_IMAGES", False)

    markdown = await doc_service.parse_readable_pdf_to_markdown(source.getvalue(), "sample.pdf")

    assert markdown is not None
    assert "Readable PDF text" in markdown
    assert "## 第 1 页" not in markdown


def test_normalize_pdf_text_removes_layout_indentation_and_large_blank_areas():
    text = """

        条件。
              政采云与该CA公司已完成系统对接。登录平台后，在        CA绑定与解绑        页





          面，绑定CA证书的弹窗中，会显示系统已对接可用的CA服务商。

            ○ 如招标文件中有指定CA类型，则需要使用对应的CA。
    """

    normalized = _normalize_pdf_text(text)

    assert normalized.startswith("条件。")
    assert "    条件" not in normalized
    assert "\n\n\n" not in normalized
    assert "在 CA绑定与解绑 页" in normalized
    assert "○ 如招标文件中有指定CA类型，则需要使用对应的CA。" in normalized


def test_normalize_extracted_pdf_image_flattens_transparency_on_white():
    image = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    image.putpixel((1, 1), (45, 45, 45, 255))
    source = BytesIO()
    image.save(source, format="PNG")

    normalized = _normalize_extracted_pdf_image_bytes(source.getvalue())

    assert normalized is not None
    with Image.open(BytesIO(normalized)) as result:
        assert result.mode == "RGB"
        assert result.getpixel((0, 0)) == (255, 255, 255)
        assert result.getpixel((1, 1)) == (45, 45, 45)


def test_pdf_image_validation_rejects_solid_black_but_keeps_detailed_dark_image():
    solid_black = Image.new("RGB", (20, 20), (0, 0, 0))
    solid_source = BytesIO()
    solid_black.save(solid_source, format="PNG")

    detailed_dark = Image.new("RGB", (20, 20), (2, 2, 2))
    for coordinate in range(20):
        detailed_dark.putpixel((coordinate, coordinate), (90, 90, 90))
    detailed_source = BytesIO()
    detailed_dark.save(detailed_source, format="PNG")

    assert _is_probably_invalid_extracted_pdf_image(solid_source.getvalue())
    assert not _is_probably_invalid_extracted_pdf_image(detailed_source.getvalue())


def test_pdf_image_extraction_falls_back_when_primary_render_is_black(monkeypatch):
    black = BytesIO()
    Image.new("RGB", (10, 10), (0, 0, 0)).save(black, format="PNG")
    visible = BytesIO()
    Image.new("RGB", (10, 10), (240, 180, 80)).save(visible, format="PNG")

    monkeypatch.setattr(doc_service, "_pymupdf_image_crop_to_png_bytes", lambda *_args: black.getvalue())
    monkeypatch.setattr(doc_service, "_pdfplumber_image_crop_to_png_bytes", lambda *_args: visible.getvalue())
    monkeypatch.setattr(doc_service, "_pdfplumber_image_to_png_bytes", lambda *_args: None)

    result = _extract_visible_pdf_image_bytes(object(), object(), {})

    assert result == visible.getvalue()


def test_pdf_header_footer_detection_uses_page_margins():
    class Page:
        height = 800

    page = Page()

    assert _pdf_header_footer_margin(page) == 60
    assert _is_pdf_header_footer_item(page, {"top": 12, "bottom": 24})
    assert _is_pdf_header_footer_item(page, {"top": 775, "bottom": 790})
    assert not _is_pdf_header_footer_item(page, {"top": 120, "bottom": 136})
    assert _is_pdf_header_footer_bbox(page, (0, 10, 500, 30))
    assert _is_pdf_header_footer_bbox(page, (0, 760, 500, 790))
    assert not _is_pdf_header_footer_bbox(page, (0, 100, 500, 140))


def test_upload_pdf_images_keeps_other_images_when_one_image_fails(monkeypatch):
    class FakePdf:
        pages = [SimpleNamespace(images=[{"id": 1}, {"id": 2}])]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

    monkeypatch.setattr(doc_service.settings, "DOCUMENT_PARSE_EXTRACT_PDF_IMAGES", True)
    monkeypatch.setitem(sys.modules, "pdfplumber", SimpleNamespace(open=lambda _source: FakePdf()))
    monkeypatch.setattr(
        doc_service,
        "_pdfplumber_image_crop_to_png_bytes",
        lambda _page, image: None if image["id"] == 1 else b"valid-png",
    )
    monkeypatch.setattr(doc_service, "_pdfplumber_image_to_png_bytes", lambda _image, _module: None)
    monkeypatch.setattr(
        doc_service,
        "upload_image_bytes",
        lambda *_args, filename, **_kwargs: f"https://minio.test/{filename}",
    )

    result = _upload_pdf_images(b"pdf", "sample.pdf")

    assert result == {1: [{"url": "https://minio.test/p1-2.png"}]}
