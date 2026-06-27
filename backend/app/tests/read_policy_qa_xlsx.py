"""Read the policy QA Excel file and convert rows to list[dict]."""

from __future__ import annotations

import json
import argparse
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


DEFAULT_XLSX_PATH = (
    Path(__file__).resolve().parent / "data" / "政策问答测试集200条.xlsx"
)


def _cell_to_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    return str(value).strip()


def _make_unique_headers(headers: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    unique_headers: list[str] = []
    for index, header in enumerate(headers, start=1):
        name = header or f"字段{index}"
        count = seen.get(name, 0) + 1
        seen[name] = count
        unique_headers.append(name if count == 1 else f"{name}_{count}")
    return unique_headers


def read_xlsx_as_dicts(path: str | Path = DEFAULT_XLSX_PATH) -> list[dict[str, str]]:
    # Some exported xlsx files have a wrong worksheet dimension like A1:A1 even
    # though sheet XML contains more rows. Non-read-only mode recalculates the
    # real dimension and avoids silently returning only the first cell.
    workbook = load_workbook(str(path), read_only=False, data_only=True)
    try:
        sheet = workbook.active
        rows = [
            [_cell_to_value(value) for value in row]
            for row in sheet.iter_rows(values_only=True)
        ]
    finally:
        workbook.close()

    rows = [row for row in rows if any(row)]
    if not rows:
        return []

    headers = _make_unique_headers(rows[0])
    records: list[dict[str, str]] = []
    for row in rows[1:]:
        item = {
            header: row[index] if index < len(row) else ""
            for index, header in enumerate(headers)
        }
        if any(item.values()):
            records.append(item)
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert an xlsx file to list[dict].")
    parser.add_argument("xlsx_path", nargs="?", default=str(DEFAULT_XLSX_PATH))
    parser.add_argument("--limit", type=int, default=0, help="Only print the first N rows.")
    args = parser.parse_args()

    data = read_xlsx_as_dicts(args.xlsx_path)
    if args.limit > 0:
        data = data[: args.limit]
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
