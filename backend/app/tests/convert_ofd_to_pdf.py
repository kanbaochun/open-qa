"""Convert the sample OFD invoice to PDF for local verification."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.doc_service import convert_ofd_to_pdf_bytes


DEFAULT_OFD_PATH = Path(__file__).resolve().parent / "data" / "发票示例.ofd"


def convert_file(ofd_path: str | Path, output_path: str | Path | None = None) -> Path:
    source_path = Path(ofd_path)
    if not source_path.exists():
        raise FileNotFoundError(f"OFD 文件不存在: {source_path}")

    pdf_content, pdf_filename = convert_ofd_to_pdf_bytes(
        source_path.read_bytes(),
        source_path.name,
    )

    target_path = Path(output_path) if output_path else source_path.with_name(pdf_filename)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(pdf_content)
    return target_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert OFD file to PDF.")
    parser.add_argument(
        "ofd_path",
        nargs="?",
        default=str(DEFAULT_OFD_PATH),
        help="OFD file path. Defaults to backend/app/tests/data/发票示例.ofd.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output PDF path. Defaults to the OFD file directory with .pdf suffix.",
    )
    args = parser.parse_args()

    output_path = convert_file(args.ofd_path, args.output)
    print(f"PDF 已生成: {output_path}")


if __name__ == "__main__":
    main()
