from pathlib import Path

from app.services.doc_service import parse_ofd_content_to_markdown_sync


def test_parse_invoice_ofd_from_xml_text_layer():
    sample_path = Path(__file__).parent / "data" / "发票示例.ofd"

    markdown = parse_ofd_content_to_markdown_sync(sample_path.read_bytes(), sample_path.name)

    assert markdown is not None
    assert "发票号码" in markdown
    assert "99999951" in markdown
    assert "科游迈利有限公司" in markdown
    assert "杭州融易算企业管理咨询有限公司" in markdown
    assert "*餐饮服务*餐费" in markdown
    assert "318.00" in markdown
