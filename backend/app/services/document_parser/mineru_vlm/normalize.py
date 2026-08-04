"""Compatibility exports for MinerU-style layout normalization."""

from app.services.document_parser.mineru_vlm.blocks import (
    bbox_iou,
    normalize_layout_blocks,
    sanitize_model_content,
)

__all__ = ["bbox_iou", "normalize_layout_blocks", "sanitize_model_content"]
