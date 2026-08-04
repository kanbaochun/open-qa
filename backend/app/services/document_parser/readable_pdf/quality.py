"""Text-layer quality checks used before local PDF extraction."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re
import unicodedata


SIGNAL_RE = re.compile(r"[A-Za-z0-9\u3400-\u4dbf\u4e00-\u9fff]")


@dataclass(frozen=True)
class TextLayerQuality:
    page_count: int
    readable_pages: int
    text_chars: int
    signal_chars: int
    control_chars: int
    replacement_chars: int
    readable_page_ratio: float
    signal_ratio: float
    accepted: bool

    def to_dict(self) -> dict[str, int | float | bool]:
        return asdict(self)


def normalize_pdf_text(value: str) -> str:
    lines: list[str] = []
    previous_blank = False
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for raw_line in value.splitlines():
        visible = "".join(
            char
            for char in raw_line
            if char == "\t" or not unicodedata.category(char).startswith("C")
        )
        line = re.sub(r"[ \t\u3000]{2,}", " ", visible).strip()
        if line:
            lines.append(line)
            previous_blank = False
        elif lines and not previous_blank:
            lines.append("")
            previous_blank = True
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def assess_text_layer(
    page_texts: list[str],
    *,
    min_text_chars: int,
    min_readable_page_ratio: float,
) -> TextLayerQuality:
    text_chars = 0
    signal_chars = 0
    control_chars = 0
    replacement_chars = 0
    readable_pages = 0

    for raw_text in page_texts:
        control_count = sum(
            1
            for char in raw_text
            if unicodedata.category(char).startswith("C") and char not in "\n\r\t"
        )
        replacement_count = raw_text.count("\ufffd")
        normalized = normalize_pdf_text(raw_text)
        visible_count = len(re.sub(r"\s+", "", normalized))
        page_signal_count = len(SIGNAL_RE.findall(normalized))
        text_chars += visible_count
        signal_chars += page_signal_count
        control_chars += control_count
        replacement_chars += replacement_count

        noise_ratio = (control_count + replacement_count) / max(1, len(raw_text))
        page_signal_ratio = page_signal_count / max(1, visible_count)
        if page_signal_count >= 4 and page_signal_ratio >= 0.35 and noise_ratio <= 0.08:
            readable_pages += 1

    page_count = len(page_texts)
    readable_page_ratio = readable_pages / max(1, page_count)
    signal_ratio = signal_chars / max(1, text_chars)
    accepted = (
        signal_chars >= max(1, min_text_chars)
        and readable_page_ratio >= min(1.0, max(0.0, min_readable_page_ratio))
        and signal_ratio >= 0.35
    )
    return TextLayerQuality(
        page_count=page_count,
        readable_pages=readable_pages,
        text_chars=text_chars,
        signal_chars=signal_chars,
        control_chars=control_chars,
        replacement_chars=replacement_chars,
        readable_page_ratio=round(readable_page_ratio, 4),
        signal_ratio=round(signal_ratio, 4),
        accepted=accepted,
    )
