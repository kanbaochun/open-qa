import logging
import mimetypes
import os
import asyncio
import csv
import html
import io
import json
import uuid
import re
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from markdown_it import MarkdownIt
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from starlette.background import BackgroundTask

from app.config import settings
from app.core.security import get_current_user, require_admin, require_permission
from app.core.embedding_config import load_embedding_config, save_embedding_config
from app.core.minio_storage import (
    build_public_url,
    download_object_bytes,
    object_name_from_public_url,
)
from app.models.base import async_session
from app.models.knowledge import Document, DocumentChunk, KnowledgeBase, KnowledgeFaq
from app.schemas.knowledge import (
    ChunkConfigUpdate,
    ChunkListResponse,
    ChunkResponse,
    ChunkSearchRequest,
    ChunkSearchResponse,
    ChunkUpdateRequest,
    DocumentBatchParseRequest,
    DocumentBatchParseResponse,
    DocumentListResponse,
    DocumentMarkdownResponse,
    DocumentResponse,
    FaqKnowledgeListResponse,
    FaqKnowledgeImportResponse,
    FaqKnowledgePayload,
    FaqKnowledgeResponse,
    KnowledgeBaseCreate,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
    ResourceVisibilityUpdate,
)
from app.services.doc_service import (
    ACTIVE_PARSE_STATUSES,
    DEFAULT_DOCUMENT_CHUNK_CONFIG,
    DEFAULT_DOCUMENT_CHUNK_STRATEGY,
    clear_document_parsed_result,
    delete_document,
    delete_kb_faq,
    delete_knowledge_base_documents,
    create_kb_faq,
    get_chunk_by_document_and_index,
    get_chunks_by_document_and_indices,
    list_kb_documents,
    list_kb_faqs,
    save_markdown_document,
    save_uploaded_document,
    search_chunks_by_bm25,
    search_chunks_by_embedding,
    start_document_parse,
    update_document_chunk_content,
    update_document_chunk_config,
    update_kb_faq,
    convert_document_to_pdf_bytes,
    validate_file,
    decode_text_content,
    is_direct_text_file,
    parse_ooxml_to_markdown,
    parse_wps_to_markdown,
)
from app.services.parse_queue import enqueue_document_parse
from app.services.graph_retrieval_service import (
    build_knowledge_graph,
    get_graph_node_detail,
    get_graph_preview,
    get_graph_status,
    graph_search,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _normalize_visible_user_ids(user_ids: list[int]) -> list[int]:
    normalized: list[int] = []
    for item in user_ids:
        try:
            parsed = int(item)
        except (TypeError, ValueError):
            continue
        if parsed > 0 and parsed not in normalized:
            normalized.append(parsed)
    return normalized


def _is_visible_to_user(kb: KnowledgeBase, user: dict) -> bool:
    if user.get("is_super_admin"):
        return True
    if (kb.visibility_mode or "all") != "custom":
        return True
    return int(user.get("id") or 0) in _normalize_visible_user_ids(kb.visible_user_ids or [])


async def _get_visible_document(session, doc_id: int, user: dict) -> Document:
    doc = await session.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    kb = await session.get(KnowledgeBase, doc.knowledge_base_id)
    if not kb or not _is_visible_to_user(kb, user):
        raise HTTPException(status_code=404, detail="文档不存在")
    return doc


def _knowledge_base_response(kb: KnowledgeBase, document_count: int = 0) -> KnowledgeBaseResponse:
    return KnowledgeBaseResponse(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        collection_name=kb.collection_name,
        chunk_strategy=kb.chunk_strategy,
        chunk_config=kb.chunk_config or {},
        visibility_mode=kb.visibility_mode or "all",
        visible_user_ids=_normalize_visible_user_ids(kb.visible_user_ids or []),
        created_at=kb.created_at,
        updated_at=kb.updated_at,
        document_count=document_count,
    )


class GraphSearchPayload(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    max_hops: int = Field(default=1, ge=0, le=5)
    return_trace: bool = False


class MarkdownDocumentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=5_000_000)


class EmbeddingModelConfigPayload(BaseModel):
    protocol: str = Field(default="openai", max_length=50)
    base_url: str = Field(..., min_length=1, max_length=1000)
    model: str = Field(..., min_length=1, max_length=200)
    api_key: str = Field(default="", max_length=1000)


class DocumentDownloadLinkResponse(BaseModel):
    url: str
    filename: str
    public_url: str | None = None
    proxy_url: str | None = None
    expires_in: int | None = None


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def get_preview_media_type(filename: str) -> str:
    media_type, _ = mimetypes.guess_type(filename)
    return media_type or "application/octet-stream"


def is_text_preview_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in {".txt", ".md", ".markdown"}


def is_pdf_preview_file(filename: str) -> bool:
    return Path(filename).suffix.lower() == ".pdf"


def is_image_preview_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".bmp",
        ".webp",
        ".tif",
        ".tiff",
    }


def is_inline_preview_file(filename: str) -> bool:
    return is_text_preview_file(filename) or is_pdf_preview_file(filename) or is_image_preview_file(filename)


def _render_table_preview_page(title: str, tables: list[tuple[str, list[list[str]]]]) -> str:
    safe_title = html.escape(title or "文件预览")
    sections: list[str] = []
    for sheet_name, rows in tables:
        safe_sheet_name = html.escape(sheet_name)
        body_rows = []
        for row_index, row in enumerate(rows):
            tag = "th" if row_index == 0 else "td"
            cells = "".join(f"<{tag}>{html.escape(str(cell or ''))}</{tag}>" for cell in row)
            body_rows.append(f"<tr>{cells}</tr>")
        table_html = "<table>" + "".join(body_rows) + "</table>" if body_rows else "<p class=\"empty\">暂无可预览数据</p>"
        sections.append(f"<section><h2>{safe_sheet_name}</h2>{table_html}</section>")

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>{safe_title}</title>
  <style>
    body {{ margin: 0; padding: 24px; color: #1f2937; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #f8fafc; }}
    h1 {{ margin: 0 0 18px; font-size: 20px; }}
    h2 {{ margin: 22px 0 10px; font-size: 15px; color: #374151; }}
    section {{ margin-bottom: 20px; overflow: auto; border: 1px solid #e5e7eb; border-radius: 8px; background: #fff; }}
    section h2 {{ position: sticky; left: 0; margin: 0; padding: 12px 14px; border-bottom: 1px solid #e5e7eb; background: #f9fafb; }}
    table {{ width: max-content; min-width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ max-width: 360px; padding: 8px 10px; border: 1px solid #e5e7eb; text-align: left; vertical-align: top; white-space: pre-wrap; word-break: break-word; }}
    th {{ background: #f3f4f6; font-weight: 600; }}
    .empty {{ margin: 0; padding: 16px; color: #6b7280; }}
  </style>
</head>
<body>
  <h1>{safe_title}</h1>
  {''.join(sections) or '<p class="empty">暂无可预览数据</p>'}
</body>
</html>"""


def render_spreadsheet_preview(filename: str, content: bytes, max_rows: int = 200) -> HTMLResponse:
    ext = Path(filename).suffix.lower()
    tables: list[tuple[str, list[list[str]]]] = []
    if ext == ".csv":
        text = decode_text_content(content)
        rows = [[str(cell or "") for cell in row] for row in csv.reader(io.StringIO(text))]
        tables.append((Path(filename).stem or "CSV", rows[:max_rows]))
    elif ext == ".xlsx":
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            sheet = workbook.worksheets[0] if workbook.worksheets else None
            if sheet is not None:
                rows: list[list[str]] = []
                for index, row in enumerate(sheet.iter_rows(values_only=True)):
                    if index >= max_rows:
                        break
                    values = ["" if cell is None else str(cell) for cell in row]
                    if any(value.strip() for value in values):
                        rows.append(values)
                tables.append((sheet.title, rows))
        finally:
            workbook.close()
    else:
        raise HTTPException(status_code=415, detail="不支持该表格文件预览")

    return HTMLResponse(_render_table_preview_page(filename, tables))


async def render_pdf_style_preview(filename: str, content: bytes) -> Response:
    try:
        pdf_content, pdf_filename = await asyncio.to_thread(convert_document_to_pdf_bytes, content, filename)
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    return Response(
        pdf_content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition("inline", pdf_filename),
        },
    )


async def render_wps_preview(filename: str, content: bytes) -> HTMLResponse:
    try:
        markdown = await parse_wps_to_markdown(content, filename)
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("WPS preview failed: %s", filename)
        raise HTTPException(status_code=500, detail="WPS 文件预览生成失败") from exc
    return render_public_text_document(filename, markdown)


async def render_ooxml_preview(filename: str, content: bytes) -> HTMLResponse:
    try:
        markdown = await parse_ooxml_to_markdown(content, filename)
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("OOXML preview failed: %s", filename)
        raise HTTPException(status_code=500, detail="Office 文件预览生成失败") from exc
    return render_public_text_document(filename, markdown)


def content_disposition(disposition_type: str, filename: str) -> str:
    original_name = Path(filename or "download").name
    suffix = Path(original_name).suffix
    safe_ascii_name = f"download{suffix or ''}"
    encoded_name = quote(original_name)
    return f'{disposition_type}; filename="{safe_ascii_name}"; filename*=UTF-8\'\'{encoded_name}'


async def load_document_minio_bytes(doc: Document) -> bytes:
    object_name = get_document_minio_object_name(doc)

    if not object_name:
        raise HTTPException(status_code=404, detail="文件未上传到 MinIO，无法预览源文件")

    try:
        return await asyncio.to_thread(download_object_bytes, object_name)
    except Exception as exc:
        logger.exception("Failed to download document from MinIO: doc_id=%s object=%s", doc.id, object_name)
        raise HTTPException(status_code=404, detail="MinIO 源文件读取失败") from exc


def get_document_minio_object_name(doc: Document) -> str | None:
    object_name = doc.minio_object_name
    if not object_name and getattr(doc, "minio_url", None):
        object_name = object_name_from_public_url(doc.minio_url)
    return object_name


def get_document_minio_download_url(doc: Document) -> tuple[str, int | None]:
    object_name = get_document_minio_object_name(doc)
    if not object_name:
        raise HTTPException(status_code=404, detail="文件未上传到 MinIO，无法下载源文件")

    public_url = getattr(doc, "minio_url", None) or build_public_url(object_name)
    return public_url, None


async def open_minio_public_stream(url: str) -> tuple[httpx.AsyncClient, httpx.Response]:
    client = httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(
            connect=settings.MINIO_CONNECT_TIMEOUT_SECONDS,
            read=settings.MINIO_READ_TIMEOUT_SECONDS,
            write=30.0,
            pool=30.0,
        ),
    )
    try:
        request = client.build_request("GET", url)
        response = await client.send(request, stream=True)
        if response.status_code >= 400:
            await response.aclose()
            await client.aclose()
            raise HTTPException(status_code=502, detail=f"MinIO 文件读取失败: HTTP {response.status_code}")
        return client, response
    except HTTPException:
        raise
    except Exception as exc:
        await client.aclose()
        logger.exception("Failed to open MinIO public URL: %s", url)
        raise HTTPException(status_code=502, detail="MinIO 文件读取失败") from exc


async def close_minio_public_stream(client: httpx.AsyncClient, response: httpx.Response) -> None:
    await response.aclose()
    await client.aclose()


def render_public_text_document(filename: str, content: str) -> HTMLResponse:
    display_title = Path(filename or "知识库原文").stem
    safe_title = html.escape(display_title or filename or "知识库原文")
    rendered_content = MarkdownIt("commonmark", {"html": True, "breaks": True}).enable("table").render(content or "")
    safe_content = sanitize_public_html(rendered_content)
    return HTMLResponse(
        f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{safe_title}</title>
  <style>
    :root {{
      color: #1f2937;
      background: #eef4fb;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      min-height: 100vh;
      margin: 0;
      background:
        radial-gradient(circle at 18% 8%, rgba(59, 130, 246, 0.16), transparent 30%),
        radial-gradient(circle at 88% 12%, rgba(20, 184, 166, 0.12), transparent 28%),
        linear-gradient(135deg, #edf6ff 0%, #f8fbff 48%, #eef7f5 100%);
    }}
    main {{
      width: min(1080px, calc(100% - 48px));
      margin: 0 auto;
      padding: 40px 0 72px;
    }}
    article {{
      overflow: hidden;
      border: 1px solid rgba(203, 213, 225, 0.92);
      border-radius: 14px;
      background: rgba(255, 255, 255, 0.94);
      box-shadow: 0 22px 56px rgba(15, 23, 42, 0.10);
      backdrop-filter: blur(18px);
    }}
    header {{
      padding: 24px 32px 18px;
      border-bottom: 1px solid rgba(226, 232, 240, 0.9);
      background: linear-gradient(180deg, rgba(248, 250, 252, 0.96), rgba(255, 255, 255, 0.86));
    }}
    h1 {{
      margin: 0;
      color: #0f172a;
      font-size: 22px;
      line-height: 1.45;
      overflow-wrap: anywhere;
    }}
    .doc-meta {{
      margin-top: 8px;
      color: #64748b;
      font-size: 13px;
    }}
    .doc-body {{
      padding: 32px;
    }}
    .markdown-content {{
      min-height: 420px;
      color: #1f2937;
      font-size: 15px;
      line-height: 1.85;
      overflow-wrap: anywhere;
    }}
    .markdown-content > :first-child {{ margin-top: 0; }}
    .markdown-content > :last-child {{ margin-bottom: 0; }}
    .markdown-content h1,
    .markdown-content h2,
    .markdown-content h3 {{
      color: #0f172a;
      line-height: 1.55;
      font-weight: 700;
      overflow-wrap: anywhere;
    }}
    .markdown-content h1 {{ margin: 24px 0 12px; font-size: 20px; }}
    .markdown-content h2 {{ margin: 22px 0 10px; font-size: 18px; }}
    .markdown-content h3 {{ margin: 18px 0 8px; font-size: 16px; }}
    .markdown-content > h1:first-child,
    .markdown-content > h2:first-child,
    .markdown-content > h3:first-child {{ margin-top: 0; }}
    .markdown-content p {{ margin: 0 0 14px; }}
    .markdown-content ul,
    .markdown-content ol {{ margin: 0 0 16px; padding-left: 1.6em; }}
    .markdown-content li {{ margin: 4px 0; }}
    .markdown-content blockquote {{
      margin: 18px 0;
      padding: 10px 14px;
      border-left: 4px solid #93c5fd;
      border-radius: 8px;
      background: #eff6ff;
      color: #475569;
    }}
    .markdown-content a {{
      color: #2563eb;
      text-decoration: none;
    }}
    .markdown-content a:hover {{
      text-decoration: underline;
    }}
    .markdown-content img {{
      display: block;
      max-width: 100%;
      height: auto;
      margin: 18px auto;
      border-radius: 10px;
      box-shadow: 0 10px 24px rgba(15, 23, 42, 0.08);
    }}
    .markdown-content table {{
      width: 100%;
      margin: 18px 0;
      border-collapse: collapse;
      font-size: 14px;
    }}
    .markdown-content th,
    .markdown-content td {{
      padding: 10px 12px;
      border: 1px solid #dbe3ef;
      text-align: left;
      vertical-align: top;
    }}
    .markdown-content th {{
      background: #f1f5f9;
      color: #0f172a;
      font-weight: 700;
    }}
    .markdown-content tr:nth-child(even) td {{ background: #fafcff; }}
    .markdown-content code {{
      padding: 2px 5px;
      border-radius: 5px;
      background: #f1f5f9;
      color: #0f172a;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
      font-size: 0.92em;
    }}
    .markdown-content pre {{
      overflow-x: auto;
      margin: 18px 0;
      padding: 14px 16px;
      border-radius: 10px;
      background: #0f172a;
      color: #e2e8f0;
      line-height: 1.7;
    }}
    .markdown-content pre code {{
      padding: 0;
      background: transparent;
      color: inherit;
    }}
    @media (max-width: 760px) {{
      main {{
        width: calc(100% - 28px);
        padding: 18px 0 40px;
      }}
      header {{
        padding: 18px 18px 14px;
      }}
      h1 {{
        font-size: 18px;
      }}
      .doc-body {{
        padding: 18px;
      }}
      .markdown-content {{
        min-height: 320px;
        font-size: 13px;
        line-height: 1.75;
      }}
      .markdown-content h1 {{ font-size: 18px; }}
      .markdown-content h2 {{ font-size: 16.5px; }}
      .markdown-content h3 {{ font-size: 15px; }}
      .markdown-content table {{ display: block; overflow-x: auto; }}
    }}
  </style>
</head>
<body>
  <main>
    <article>
      <header>
        <h1>{safe_title}</h1>
        <div class="doc-meta">知识库原文</div>
      </header>
      <section class="doc-body">
        <div class="markdown-content">{safe_content}</div>
      </section>
    </article>
  </main>
</body>
</html>"""
    )


def sanitize_public_html(value: str) -> str:
    cleaned = re.sub(r"<\s*(script|style)[^>]*>[\s\S]*?<\s*/\s*\1\s*>", "", value or "", flags=re.I)
    cleaned = re.sub(r"\s+on[a-zA-Z]+\s*=\s*(['\"]).*?\1", "", cleaned)
    cleaned = re.sub(r"\s+href\s*=\s*(['\"])\s*javascript:[\s\S]*?\1", "", cleaned, flags=re.I)

    allowed_tags = {
        "a",
        "blockquote",
        "br",
        "code",
        "div",
        "em",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "img",
        "li",
        "ol",
        "p",
        "pre",
        "s",
        "span",
        "strong",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "ul",
    }
    allowed_attrs = {
        "a": {"href", "title"},
        "img": {"src", "alt", "title", "loading"},
        "td": {"colspan", "rowspan", "align"},
        "th": {"colspan", "rowspan", "align"},
    }

    def clean_tag(match: re.Match[str]) -> str:
        tag = match.group(0)
        closing = tag.startswith("</")
        name_match = re.match(r"</?\s*([a-zA-Z0-9]+)", tag)
        if not name_match:
            return ""
        name = name_match.group(1).lower()
        if name not in allowed_tags:
            return ""
        if closing:
            return f"</{name}>"
        if tag.endswith("/>") and name in {"br", "hr", "img"}:
            self_close = " /"
        else:
            self_close = ""
        attrs: list[str] = []
        for attr_match in re.finditer(r"([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(['\"])(.*?)\2", tag):
            attr_name = attr_match.group(1).lower()
            attr_value = attr_match.group(3).strip()
            if attr_name not in allowed_attrs.get(name, set()):
                continue
            if attr_name in {"href", "src"} and re.match(r"(?i)\s*javascript:", attr_value):
                continue
            if attr_name in {"colspan", "rowspan"} and not re.fullmatch(r"\d{1,3}", attr_value):
                continue
            if attr_name == "align" and attr_value.lower() not in {"left", "center", "right"}:
                continue
            attrs.append(f'{attr_name}="{html.escape(attr_value, quote=True)}"')
        attr_text = f" {' '.join(attrs)}" if attrs else ""
        return f"<{name}{attr_text}{self_close}>"

    return re.sub(r"</?\s*[a-zA-Z0-9]+(?:\s+[^<>]*)?/?>", clean_tag, cleaned)


@router.get("/images/preview")
async def preview_minio_image(
    url: str = Query(...),
    user: dict = Depends(get_current_user),
):
    object_name = object_name_from_public_url(url)
    if not object_name:
        raise HTTPException(status_code=400, detail="图片地址不属于当前知识库资源")

    try:
        content = await asyncio.wait_for(
            asyncio.to_thread(download_object_bytes, object_name),
            timeout=10,
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="图片服务响应超时") from exc
    except Exception as exc:
        logger.exception("Image preview failed")
        raise HTTPException(status_code=404, detail="图片未找到") from exc

    return Response(
        content=content,
        media_type=get_preview_media_type(object_name),
        headers={"Cache-Control": "private, max-age=300"},
    )


# ── 向量化模型配置 ──────────────────────────────────────

@router.get("/embedding-model-config", response_model=EmbeddingModelConfigPayload)
async def get_embedding_model_config(user: dict = Depends(require_permission("knowledge:list"))):
    return load_embedding_config()


@router.put("/embedding-model-config", response_model=EmbeddingModelConfigPayload)
async def update_embedding_model_config(
    body: EmbeddingModelConfigPayload,
    user: dict = Depends(require_permission("knowledge:list")),
):
    protocol = body.protocol.strip().lower() or "openai"
    if protocol not in {"openai", "openai-compatible"}:
        raise HTTPException(status_code=400, detail="当前仅支持 OpenAI 兼容协议")
    return save_embedding_config(
        {
            "protocol": protocol,
            "base_url": body.base_url.strip(),
            "model": body.model.strip(),
            "api_key": body.api_key.strip(),
        }
    )


# ── 知识库 CRUD ────────────────────────────────────────

@router.post("/bases", response_model=KnowledgeBaseResponse)
async def create_knowledge_base(
    body: KnowledgeBaseCreate, user: dict = Depends(require_permission("knowledge:list"))
):
    async with async_session() as session:
        # Check for duplicate name
        existing = await session.execute(
            select(KnowledgeBase).where(KnowledgeBase.name == body.name)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="知识库名称已存在")

        kb = KnowledgeBase(
            name=body.name,
            description=body.description,
            collection_name=f"kb_{uuid.uuid4().hex[:12]}",
            chunk_strategy=DEFAULT_DOCUMENT_CHUNK_STRATEGY,
            chunk_config=DEFAULT_DOCUMENT_CHUNK_CONFIG.copy(),
            visibility_mode="all",
            visible_user_ids=[],
        )
        session.add(kb)
        await session.commit()
        await session.refresh(kb)

        return _knowledge_base_response(kb, 0)


@router.get("/bases", response_model=list[KnowledgeBaseResponse])
async def list_knowledge_bases(user: dict = Depends(get_current_user)):
    async with async_session() as session:
        doc_counts = (
            select(
                Document.knowledge_base_id.label("knowledge_base_id"),
                func.count(Document.id).label("doc_count"),
            )
            .group_by(Document.knowledge_base_id)
            .subquery()
        )
        result = await session.execute(
            select(
                KnowledgeBase,
                func.coalesce(doc_counts.c.doc_count, 0).label("doc_count"),
            )
            .outerjoin(doc_counts, doc_counts.c.knowledge_base_id == KnowledgeBase.id)
            .order_by(KnowledgeBase.created_at.desc())
        )
        rows = result.all()
        return [
            _knowledge_base_response(kb, doc_count)
            for kb, doc_count in rows
            if _is_visible_to_user(kb, user)
        ]


@router.get("/bases/{kb_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(kb_id: int, user: dict = Depends(get_current_user)):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb or not _is_visible_to_user(kb, user):
            raise HTTPException(status_code=404, detail="知识库不存在")

        doc_count_result = await session.execute(
            select(func.count(Document.id)).where(Document.knowledge_base_id == kb_id)
        )
        doc_count = doc_count_result.scalar() or 0

        return _knowledge_base_response(kb, doc_count)


@router.put("/bases/{kb_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(
    kb_id: int,
    body: KnowledgeBaseUpdate,
    user: dict = Depends(require_permission("knowledge:list")),
):
    new_name = body.name.strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="知识库名称不能为空")
    new_description = (body.description or "").strip()

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

        existing = await session.execute(
            select(KnowledgeBase).where(
                KnowledgeBase.name == new_name,
                KnowledgeBase.id != kb_id,
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="知识库名称已存在")

        kb.name = new_name
        kb.description = new_description
        kb.updated_at = func.now()
        await session.commit()
        await session.refresh(kb)

        doc_count_result = await session.execute(
            select(func.count(Document.id)).where(Document.knowledge_base_id == kb_id)
        )
        doc_count = doc_count_result.scalar() or 0

        return _knowledge_base_response(kb, doc_count)


@router.put("/bases/{kb_id}/visibility", response_model=KnowledgeBaseResponse)
async def update_knowledge_base_visibility(
    kb_id: int,
    body: ResourceVisibilityUpdate,
    user: dict = Depends(require_permission("knowledge:list")),
):
    visible_user_ids = _normalize_visible_user_ids(body.visible_user_ids)
    if body.visibility_mode == "custom" and not visible_user_ids:
        raise HTTPException(status_code=400, detail="请选择可见账号")

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

        kb.visibility_mode = body.visibility_mode
        kb.visible_user_ids = visible_user_ids if body.visibility_mode == "custom" else []
        kb.updated_at = func.now()
        await session.commit()
        await session.refresh(kb)

        doc_count_result = await session.execute(
            select(func.count(Document.id)).where(Document.knowledge_base_id == kb_id)
        )
        doc_count = doc_count_result.scalar() or 0
        return _knowledge_base_response(kb, doc_count)


@router.delete("/bases/{kb_id}")
async def delete_knowledge_base(kb_id: int, user: dict = Depends(require_permission("knowledge:list"))):
    deleted = await delete_knowledge_base_documents(kb_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return {"detail": "deleted"}


@router.get("/bases/{kb_id}/graph/status")
async def get_knowledge_graph_status(kb_id: int, user: dict = Depends(get_current_user)):
    try:
        return await get_graph_status(kb_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/bases/{kb_id}/graph/preview")
async def get_knowledge_graph_preview(
    kb_id: int,
    limit: int = Query(default=80, ge=10, le=160),
    user: dict = Depends(get_current_user),
):
    try:
        return await get_graph_preview(kb_id, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/bases/{kb_id}/graph/nodes/{node_type}/{node_id}")
async def get_knowledge_graph_node_detail(
    kb_id: int,
    node_type: str,
    node_id: int,
    user: dict = Depends(get_current_user),
):
    try:
        return await get_graph_node_detail(kb_id, node_type=node_type, node_id=node_id)
    except ValueError as exc:
        status_code = 400 if "不支持" in str(exc) else 404
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc


@router.post("/bases/{kb_id}/graph/build")
async def build_knowledge_graph_endpoint(kb_id: int, user: dict = Depends(require_permission("knowledge:list"))):
    async def event_stream():
        try:
            async for event in build_knowledge_graph(kb_id):
                event_type = str(event.get("type") or "status")
                yield _sse_event(event_type, event)
        except ValueError as exc:
            yield _sse_event("error", {"message": str(exc)})
        except Exception as exc:
            logger.exception("Knowledge graph build failed")
            yield _sse_event("error", {"message": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/bases/{kb_id}/graph/search")
async def search_knowledge_graph(
    kb_id: int,
    body: GraphSearchPayload,
    user: dict = Depends(get_current_user),
):
    try:
        return await graph_search(
            kb_id,
            body.query,
            top_k=body.top_k,
            max_hops=body.max_hops,
            return_trace=body.return_trace,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/bases/{kb_id}/chunk-config", response_model=KnowledgeBaseResponse)
async def update_chunk_config(
    kb_id: int,
    body: ChunkConfigUpdate,
    user: dict = Depends(require_permission("knowledge:list")),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

        kb.chunk_strategy = body.chunk_strategy
        kb.chunk_config = body.chunk_config
        kb.updated_at = func.now()
        await session.commit()
        await session.refresh(kb)

        doc_count_result = await session.execute(
            select(func.count(Document.id)).where(Document.knowledge_base_id == kb_id)
        )
        doc_count = doc_count_result.scalar() or 0

        return KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            collection_name=kb.collection_name,
            chunk_strategy=kb.chunk_strategy,
            chunk_config=kb.chunk_config or {},
            created_at=kb.created_at,
            updated_at=kb.updated_at,
            document_count=doc_count,
        )


# ── 文档管理 ────────────────────────────────────────────

@router.post("/bases/{kb_id}/documents", response_model=DocumentResponse)
async def upload_document(
    kb_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("knowledge:list")),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    try:
        validate_file(file.filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        doc = await save_uploaded_document(file, kb_id)
        return doc
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Document upload failed")
        raise HTTPException(status_code=500, detail=f"Upload failed: {e}")


@router.post("/bases/{kb_id}/documents/markdown", response_model=DocumentResponse)
async def create_markdown_document(
    kb_id: int,
    body: MarkdownDocumentCreate,
    user: dict = Depends(require_permission("knowledge:list")),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    try:
        return await save_markdown_document(kb_id, body.title, body.content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Markdown document creation failed")
        raise HTTPException(status_code=500, detail=f"Create markdown failed: {e}")


@router.get("/bases/{kb_id}/documents", response_model=DocumentListResponse)
async def get_kb_documents(
    kb_id: int,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    keyword: Annotated[str, Query(max_length=200)] = "",
    user: dict = Depends(get_current_user),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    docs, total, status_counts = await list_kb_documents(
        kb_id,
        page=page,
        page_size=page_size,
        keyword=keyword,
    )
    return DocumentListResponse(
        documents=docs,
        total=total,
        page=page,
        page_size=page_size,
        status_counts=status_counts,
    )


# ── 常见问题知识 ────────────────────────────────────────

@router.get("/bases/{kb_id}/faqs", response_model=FaqKnowledgeListResponse)
async def get_kb_faqs(
    kb_id: int,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    keyword: Annotated[str, Query(max_length=200)] = "",
    user: dict = Depends(get_current_user),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    faqs, total = await list_kb_faqs(kb_id, page=page, page_size=page_size, keyword=keyword)
    return FaqKnowledgeListResponse(
        faqs=faqs,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/bases/{kb_id}/faqs", response_model=FaqKnowledgeResponse)
async def create_faq_knowledge(
    kb_id: int,
    body: FaqKnowledgePayload,
    user: dict = Depends(require_permission("knowledge:list")),
):
    try:
        return await create_kb_faq(
            kb_id,
            body.title,
            body.answer,
            body.similar_questions,
        )
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(
            status_code=404 if detail == "知识库不存在" else 400,
            detail=detail,
        ) from exc


@router.put("/bases/{kb_id}/faqs/{faq_id}", response_model=FaqKnowledgeResponse)
async def update_faq_knowledge(
    kb_id: int,
    faq_id: int,
    body: FaqKnowledgePayload,
    user: dict = Depends(require_permission("knowledge:list")),
):
    try:
        faq = await update_kb_faq(
            kb_id,
            faq_id,
            body.title,
            body.answer,
            body.similar_questions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not faq:
        raise HTTPException(status_code=404, detail="常见问题不存在")
    return faq


@router.delete("/bases/{kb_id}/faqs/{faq_id}")
async def delete_faq_knowledge(
    kb_id: int,
    faq_id: int,
    user: dict = Depends(require_permission("knowledge:list")),
):
    deleted = await delete_kb_faq(kb_id, faq_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="常见问题不存在")
    return {"detail": "deleted"}


@router.get("/bases/{kb_id}/faqs/import-template")
async def download_faq_import_template(
    kb_id: int,
    user: dict = Depends(require_permission("knowledge:list")),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["标题", "答案", "相似问"])
    writer.writerow([
        "如何重置密码？",
        "<p>进入登录页点击忘记密码，按提示完成身份验证后重置。</p>",
        "忘记密码怎么办；密码重置流程",
    ])
    content = "\ufeff" + output.getvalue()
    filename = "faq_import_template.csv"
    return StreamingResponse(
        iter([content.encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/bases/{kb_id}/faqs/import", response_model=FaqKnowledgeImportResponse)
async def import_faq_knowledge(
    kb_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("knowledge:list")),
):
    filename = file.filename or ""
    if not filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="仅支持使用模板 CSV 文件导入")

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    content = await file.read()
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV 文件需使用 UTF-8 编码") from exc

    reader = csv.DictReader(io.StringIO(text))
    required_headers = {"标题", "答案", "相似问"}
    headers = set(reader.fieldnames or [])
    if not required_headers.issubset(headers):
        raise HTTPException(status_code=400, detail="模板表头必须包含：标题、答案、相似问")

    imported = 0
    failed = 0
    errors: list[str] = []
    total = 0
    for row_number, row in enumerate(reader, start=2):
        total += 1
        title = str(row.get("标题") or "").strip()
        answer = str(row.get("答案") or "").strip()
        similar_text = str(row.get("相似问") or "").strip()
        similar_questions = [
            item.strip()
            for item in similar_text.replace("\n", "；").replace("|", "；").split("；")
            if item.strip()
        ]
        if not title or not answer:
            failed += 1
            errors.append(f"第 {row_number} 行：标题和答案不能为空")
            continue
        try:
            await create_kb_faq(kb_id, title, answer, similar_questions)
            imported += 1
        except Exception as exc:
            failed += 1
            errors.append(f"第 {row_number} 行：{exc}")

    return FaqKnowledgeImportResponse(
        total=total,
        imported=imported,
        failed=failed,
        errors=errors[:20],
    )


@router.post(
    "/bases/{kb_id}/documents/{doc_id}/parse",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def parse_kb_document(
    kb_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("knowledge:list")),
):
    try:
        doc = await start_document_parse(doc_id, kb_id)
        if not doc:
            raise HTTPException(status_code=404, detail="文档不存在")
        await enqueue_document_parse(doc_id, kb_id)
        return doc
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Document parse failed")
        raise HTTPException(status_code=500, detail=f"Parse failed: {e}")


@router.post(
    "/bases/{kb_id}/documents/parse-batch",
    response_model=DocumentBatchParseResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def parse_kb_documents_batch(
    kb_id: int,
    body: DocumentBatchParseRequest,
    user: dict = Depends(require_permission("knowledge:list")),
):
    unique_doc_ids = list(dict.fromkeys(body.document_ids or []))
    docs: list[DocumentResponse] = []
    enqueue_jobs: list[tuple[int, int]] = []
    queued = 0

    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

        query = select(Document).where(Document.knowledge_base_id == kb_id)
        if unique_doc_ids:
            query = query.where(Document.id.in_(unique_doc_ids))
        else:
            query = query.where(Document.status.in_(["uploaded", "failed"]))
        result = await session.execute(query.order_by(Document.created_at.asc()))
        rows = list(result.scalars().all())

        for doc in rows:
            if not doc.minio_object_name:
                doc.status = "failed"
                doc.error_message = "文档缺少 MinIO 对象信息，请重新上传后解析"
                docs.append(DocumentResponse.model_validate(doc))
                continue

            if doc.status in ACTIVE_PARSE_STATUSES:
                enqueue_jobs.append((doc.id, kb_id))
                docs.append(DocumentResponse.model_validate(doc))
                continue

            doc.status = "queued"
            doc.error_message = None
            doc.chunk_count = 0
            clear_document_parsed_result(doc)
            queued += 1
            enqueue_jobs.append((doc.id, kb_id))
            docs.append(DocumentResponse.model_validate(doc))

        await session.commit()

    for doc_id, target_kb_id in enqueue_jobs:
        await enqueue_document_parse(doc_id, target_kb_id)

    return DocumentBatchParseResponse(
        documents=docs,
        total=len(docs),
        queued=queued,
    )


@router.put(
    "/bases/{kb_id}/documents/{doc_id}/chunk-config",
    response_model=DocumentResponse,
)
async def update_document_config(
    kb_id: int,
    doc_id: int,
    body: ChunkConfigUpdate,
    user: dict = Depends(require_permission("knowledge:list")),
):
    doc = await update_document_chunk_config(
        doc_id,
        kb_id,
        body.chunk_strategy,
        body.chunk_config,
    )
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return doc


@router.delete("/bases/{kb_id}/documents/{doc_id}")
async def delete_kb_document(
    kb_id: int, doc_id: int, user: dict = Depends(require_permission("knowledge:list"))
):
    try:
        deleted = await delete_document(doc_id, kb_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="文档不存在")
    except Exception as e:
        logger.exception("Document deletion failed")
        raise HTTPException(status_code=500, detail=str(e))
    return {"detail": "deleted"}


@router.get("/bases/{kb_id}/documents/{doc_id}/preview")
async def preview_document(
    kb_id: int, doc_id: int, user: dict = Depends(get_current_user)
):
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc or doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=404, detail="文档不存在")

    if is_inline_preview_file(doc.filename):
        content = await load_document_minio_bytes(doc)
        if is_text_preview_file(doc.filename):
            return render_public_text_document(doc.filename, decode_text_content(content))
        if is_pdf_preview_file(doc.filename):
            return await render_pdf_style_preview(doc.filename, content)
        return Response(
            content,
            media_type=get_preview_media_type(doc.filename),
            headers={
                "Content-Disposition": content_disposition("inline", doc.filename),
            },
        )

    content = await load_document_minio_bytes(doc)
    return Response(
        content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": content_disposition("attachment", doc.filename),
        },
    )


@router.get("/public/documents/{doc_id}/original")
async def public_document_original(doc_id: int):
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="文档不存在")

    if is_inline_preview_file(doc.filename):
        content = await load_document_minio_bytes(doc)
        if is_text_preview_file(doc.filename):
            return render_public_text_document(doc.filename, decode_text_content(content))
        if is_pdf_preview_file(doc.filename):
            return await render_pdf_style_preview(doc.filename, content)
        return Response(
            content,
            media_type=get_preview_media_type(doc.filename),
            headers={
                "Content-Disposition": content_disposition("inline", doc.filename),
            },
        )

    content = await load_document_minio_bytes(doc)
    return Response(
        content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": content_disposition("attachment", doc.filename),
        },
    )


@router.get("/public/faqs/{faq_id}", response_class=HTMLResponse)
async def public_faq_original(faq_id: int):
    async with async_session() as session:
        faq = await session.get(KnowledgeFaq, faq_id)
        if not faq:
            raise HTTPException(status_code=404, detail="常见问题不存在")

    safe_title = html.escape(faq.title)
    safe_answer = sanitize_public_html(faq.answer)
    similar_items = "".join(f"<li>{html.escape(item)}</li>" for item in (faq.similar_questions or []))
    similar_html = f"<section><h2>相似问</h2><ul>{similar_items}</ul></section>" if similar_items else ""
    return HTMLResponse(
        f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{safe_title}</title>
  <style>
    body {{ margin: 0; background: #f6f8fb; color: #1f2937; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    main {{ max-width: 880px; margin: 0 auto; padding: 32px 18px 56px; }}
    article {{ border: 1px solid #e5e7eb; border-radius: 8px; background: #fff; padding: 28px; box-shadow: 0 10px 28px rgba(15, 23, 42, 0.06); }}
    h1 {{ margin: 0 0 18px; font-size: 28px; line-height: 1.35; }}
    h2 {{ margin: 24px 0 12px; font-size: 17px; }}
    .answer {{ line-height: 1.8; font-size: 15px; }}
    .hint {{ margin-top: 24px; color: #64748b; font-size: 13px; }}
  </style>
</head>
<body>
  <main>
    <article>
      <h1>{safe_title}</h1>
      {similar_html}
      <section>
        <h2>答案</h2>
        <div class="answer">{safe_answer}</div>
      </section>
      <div class="hint">该页面由知识库常见问题原文生成，可用于核对机器人回答依据。</div>
    </article>
  </main>
</body>
</html>"""
    )


@router.get("/bases/{kb_id}/documents/{doc_id}/download")
async def download_document(
    kb_id: int, doc_id: int, user: dict = Depends(get_current_user)
):
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc or doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=404, detail="文档不存在")

    url, expires_in = get_document_minio_download_url(doc)
    return DocumentDownloadLinkResponse(
        url=url,
        filename=doc.filename,
        public_url=url,
        proxy_url=f"/api/knowledge/bases/{kb_id}/documents/{doc_id}/download-proxy",
        expires_in=expires_in,
    )


@router.get("/bases/{kb_id}/documents/{doc_id}/download-proxy")
async def proxy_download_document(
    kb_id: int, doc_id: int, user: dict = Depends(get_current_user)
):
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc or doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=404, detail="文档不存在")

    url, _ = get_document_minio_download_url(doc)
    client, response = await open_minio_public_stream(url)
    return StreamingResponse(
        response.aiter_bytes(),
        media_type=get_preview_media_type(doc.filename),
        headers={
            "Content-Disposition": content_disposition("attachment", doc.filename),
        },
        background=BackgroundTask(close_minio_public_stream, client, response),
    )


# ── 切片详情 ────────────────────────────────────────────

@router.get("/documents/{doc_id}/chunks", response_model=ChunkListResponse)
async def get_document_chunks(
    doc_id: int, user: dict = Depends(get_current_user)
):
    async with async_session() as session:
        doc = await session.get(Document, doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="文档不存在")

        result = await session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == doc_id)
            .order_by(DocumentChunk.chunk_index.asc())
        )
        chunks = result.scalars().all()

        return ChunkListResponse(
            chunks=[ChunkResponse.model_validate(c) for c in chunks],
            total=len(chunks),
        )


@router.get("/documents/{doc_id}/markdown", response_model=DocumentMarkdownResponse)
async def get_document_parsed_markdown(
    doc_id: int,
    user: dict = Depends(get_current_user),
):
    async with async_session() as session:
        doc = await _get_visible_document(session, doc_id, user)
        if not doc.has_parsed_markdown:
            raise HTTPException(status_code=404, detail="Markdown 解析结果不存在，请先解析文档")
        return DocumentMarkdownResponse(
            document_id=doc.id,
            filename=doc.filename,
            content=doc.parsed_markdown or "",
            parse_engine=doc.parse_engine,
            parse_model=doc.parse_model,
            parse_version=doc.parse_version,
            parse_metadata=doc.parse_metadata or {},
            parsed_at=doc.parsed_at,
        )


@router.get("/documents/{doc_id}/markdown/download")
async def download_document_parsed_markdown(
    doc_id: int,
    user: dict = Depends(get_current_user),
):
    async with async_session() as session:
        doc = await _get_visible_document(session, doc_id, user)
        if not doc.has_parsed_markdown:
            raise HTTPException(status_code=404, detail="Markdown 解析结果不存在，请先解析文档")
        filename = f"{Path(doc.filename).stem or 'document'}-parsed.md"
        return Response(
            content=(doc.parsed_markdown or "").encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": content_disposition("attachment", filename),
                "Cache-Control": "no-store",
            },
        )


@router.put("/documents/{doc_id}/chunks/{chunk_id}", response_model=ChunkResponse)
async def update_document_chunk(
    doc_id: int,
    chunk_id: int,
    body: ChunkUpdateRequest,
    user: dict = Depends(require_admin),
):
    try:
        chunk = await update_document_chunk_content(
            doc_id,
            chunk_id,
            body.chunk_content,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ChunkResponse.model_validate(chunk)


@router.post(
    "/bases/{kb_id}/chunks/search/bm25",
    response_model=ChunkSearchResponse,
)
async def search_chunks_bm25(
    kb_id: int,
    body: ChunkSearchRequest,
    user: dict = Depends(get_current_user),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    results = await search_chunks_by_bm25(kb_id, body.query, body.top_k)
    return ChunkSearchResponse(results=results, total=len(results))


@router.post(
    "/bases/{kb_id}/chunks/search/vector",
    response_model=ChunkSearchResponse,
)
async def search_chunks_vector(
    kb_id: int,
    body: ChunkSearchRequest,
    user: dict = Depends(get_current_user),
):
    async with async_session() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")

    results = await search_chunks_by_embedding(kb_id, body.query, body.top_k)
    return ChunkSearchResponse(results=results, total=len(results))


@router.get(
    "/bases/{kb_id}/documents/{document_id}/chunks",
    response_model=ChunkListResponse,
)
async def get_document_chunks_by_indices(
    kb_id: int,
    document_id: int,
    chunk_index: Annotated[list[int], Query(min_length=1)],
    user: dict = Depends(get_current_user),
):
    chunks = await get_chunks_by_document_and_indices(
        kb_id,
        document_id,
        chunk_index,
    )
    if not chunks:
        raise HTTPException(status_code=404, detail="切片不存在")
    return ChunkListResponse(
        chunks=[ChunkResponse.model_validate(chunk) for chunk in chunks],
        total=len(chunks),
    )


@router.get(
    "/bases/{kb_id}/documents/{document_id}/chunks/{chunk_index}",
    response_model=ChunkResponse,
)
async def get_document_chunk_by_index(
    kb_id: int,
    document_id: int,
    chunk_index: int,
    user: dict = Depends(get_current_user),
):
    chunk = await get_chunk_by_document_and_index(kb_id, document_id, chunk_index)
    if not chunk:
        raise HTTPException(status_code=404, detail="切片不存在")
    return ChunkResponse.model_validate(chunk)


@router.get("/health")
async def knowledge_health(user: dict = Depends(get_current_user)):
    async with async_session() as session:
        result = await session.execute(select(func.count(KnowledgeBase.id)))
        kb_count = result.scalar() or 0
        doc_result = await session.execute(select(func.count(Document.id)))
        doc_count = doc_result.scalar() or 0
    return {"status": "ok", "knowledge_base_count": kb_count, "document_count": doc_count}
