"""Typed parser failures used to make fallback decisions explicit."""


class DocumentParserError(RuntimeError):
    pass


class UnsupportedDocumentError(DocumentParserError):
    pass


class DocumentLimitError(DocumentParserError):
    pass


class PdfRenderError(DocumentParserError):
    pass


class ReadablePdfError(DocumentParserError):
    """Local text-layer PDF parsing failed."""


class UnreadablePdfError(ReadablePdfError):
    """The PDF has no sufficiently reliable embedded text layer."""


class VlmInferenceError(DocumentParserError):
    pass


class RetryableVlmError(VlmInferenceError):
    """Connectivity, timeout, rate-limit, or server failures eligible for fallback."""


class ModelOutputError(VlmInferenceError):
    """A successful model call returned structurally invalid output."""
