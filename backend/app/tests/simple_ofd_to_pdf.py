"""A minimal easyofd OFD-to-PDF example."""

from pathlib import Path
import sys

from easyofd.ofd import OFD
from easyofd.draw.draw_pdf import DrawPDF
from easyofd.parser_ofd.file_content_parser import ContentFileParser


def register_chinese_fonts() -> None:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    font_path = Path("/System/Library/Fonts/STHeiti Medium.ttc")
    if not font_path.exists():
        font_path = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    if not font_path.exists():
        return

    for font_name in ["宋体", "SimSun", "楷体", "KaiTi", "SimHei", "黑体", "CourierNew"]:
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, str(font_path)))


def patch_easyofd_for_missing_text_id() -> None:
    original_init = ContentFileParser.__init__
    original_fetch_cell_info = ContentFileParser.fetch_cell_info

    def init(self, xml_obj):
        if not xml_obj:
            xml_obj = {"_empty": ""}
        original_init(self, xml_obj)

    def fetch_cell_info(self, row, text_object):
        if isinstance(row, dict) and "@ID" not in row:
            row = {**row, "@ID": ""}
        return original_fetch_cell_info(self, row, text_object)

    ContentFileParser.__init__ = init
    ContentFileParser.fetch_cell_info = fetch_cell_info


def patch_easyofd_for_text_rendering() -> None:
    def draw_chars(self, canvas, text_list, fonts, page_size, drawparams):
        for item in text_list:
            text = str(item.get("text") or "")
            if not text.strip():
                continue
            pos = item.get("pos") or [0, 0]
            x = float(pos[0]) * self.OP
            y = (float(page_size[3]) - float(pos[1])) * self.OP
            font_size = float(item.get("size") or 3.175) * self.OP
            canvas.setFont("宋体", font_size)
            canvas.drawString(x, y, text)

    DrawPDF.draw_chars = draw_chars


# 替换为你的 OFD 文件路径，也可以通过命令行第一个参数传入
ofd_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "data" / "发票示例.ofd"
pdf_path = Path(sys.argv[2]) if len(sys.argv) > 2 else ofd_path.with_suffix(".pdf")

register_chinese_fonts()
patch_easyofd_for_missing_text_id()
patch_easyofd_for_text_rendering()

ofd = OFD()
try:
    # 当前 easyofd 版本不支持 OFD(ofd_path)，需要先创建 OFD()，再 read(..., fmt="path")
    ofd.read(str(ofd_path), fmt="path")
    pdf_bytes = ofd.to_pdf()

    with open(pdf_path, "wb") as f:
        f.write(pdf_bytes)
finally:
    ofd.del_data()

print(f"转换成功: {pdf_path}")
