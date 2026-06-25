from __future__ import annotations

import json
import asyncio
from datetime import datetime
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from starlette.responses import StreamingResponse

from app.core.agent import stream_agent_response
from app.core.security import require_admin
from app.services.llm_wiki_service import (
    LLM_WIKI_DIR,
    LlmWikiError,
    create_directory,
    delete_path,
    list_tree,
    read_file,
    save_upload,
    validate_ingest_source,
    write_file,
)

router = APIRouter(prefix="/api/llm-wiki", tags=["llm-wiki"])


class LlmWikiFilePayload(BaseModel):
    path: str = Field(min_length=1, max_length=1000)
    content: str = ""


class LlmWikiDirectoryPayload(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


class LlmWikiIngestPayload(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


class LlmWikiWorkflowPayload(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    path: str = Field(default="", max_length=1000)
    question: str = Field(default="", max_length=2000)
    save: bool = False
    save_path: str = Field(default="", max_length=1000)
    json_output: bool = False
    no_infer: bool = False
    clean: bool = False


def _handle_error(exc: Exception) -> HTTPException:
    if isinstance(exc, FileNotFoundError):
        return HTTPException(status_code=404, detail=str(exc) or "文件不存在")
    if isinstance(exc, LlmWikiError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="LLM Wiki 文件操作失败")


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _workflow_command(payload: LlmWikiWorkflowPayload) -> tuple[list[str], str]:
    action = payload.action.strip()
    if action == "ingest":
        source_path = validate_ingest_source(payload.path)
        return ["python3", "tools/ingest.py", source_path], f"摄取 {source_path}"
    if action == "query":
        question = payload.question.strip()
        if not question:
            raise LlmWikiError("请输入查询问题")
        command = ["python3", "tools/query.py", question]
        if payload.save:
            save_path = payload.save_path.strip()
            if not save_path:
                save_path = f"syntheses/query-{datetime.now().strftime('%Y%m%d%H%M%S')}.md"
            posix_save_path = PurePosixPath(save_path.replace("\\", "/"))
            if posix_save_path.is_absolute() or any(part in ("", ".", "..") for part in posix_save_path.parts):
                raise LlmWikiError("查询结果保存路径非法")
            command.append("--save")
            command.append(posix_save_path.as_posix())
        return command, "查询 Wiki"
    if action == "health":
        command = ["python3", "tools/health.py"]
        if payload.json_output:
            command.append("--json")
        if payload.save:
            command.append("--save")
        return command, "健康检查"
    if action == "lint":
        command = ["python3", "tools/lint.py"]
        if payload.save:
            command.append("--save")
        return command, "内容质量检查"
    if action == "build_graph":
        command = ["python3", "tools/build_graph.py"]
        if payload.no_infer:
            command.append("--no-infer")
        if payload.clean:
            command.append("--clean")
        return command, "构建知识图谱"
    if action == "graph_report":
        command = ["python3", "tools/build_graph.py", "--report"]
        if payload.save:
            command.append("--save")
        return command, "图谱报告"
    raise LlmWikiError("不支持的 LLM Wiki 工作流")


async def _stream_process(command: list[str]):
    process = await asyncio.create_subprocess_exec(
        *command,
        cwd=LLM_WIKI_DIR,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    assert process.stdout is not None
    while True:
        line = await process.stdout.readline()
        if not line:
            break
        yield line.decode("utf-8", errors="replace")
    return_code = await process.wait()
    if return_code != 0:
        raise RuntimeError(f"命令执行失败，退出码 {return_code}")


@router.get("/tree")
async def get_llm_wiki_tree(user: dict = Depends(require_admin)):
    return list_tree()


@router.get("/files")
async def get_llm_wiki_file(path: str = Query(min_length=1, max_length=1000), user: dict = Depends(require_admin)):
    try:
        return read_file(path)
    except Exception as exc:
        raise _handle_error(exc) from exc


@router.put("/files")
async def update_llm_wiki_file(
    payload: LlmWikiFilePayload,
    user: dict = Depends(require_admin),
):
    try:
        return write_file(payload.path, payload.content, overwrite=True)
    except Exception as exc:
        raise _handle_error(exc) from exc


@router.post("/files")
async def create_llm_wiki_file(
    payload: LlmWikiFilePayload,
    user: dict = Depends(require_admin),
):
    try:
        return write_file(payload.path, payload.content, overwrite=False)
    except Exception as exc:
        raise _handle_error(exc) from exc


@router.post("/directories")
async def create_llm_wiki_directory(
    payload: LlmWikiDirectoryPayload,
    user: dict = Depends(require_admin),
):
    try:
        return create_directory(payload.path)
    except Exception as exc:
        raise _handle_error(exc) from exc


@router.post("/upload")
async def upload_llm_wiki_file(
    directory: str = Form(..., min_length=1, max_length=1000),
    file: UploadFile = File(...),
    user: dict = Depends(require_admin),
):
    try:
        content = await file.read()
        return save_upload(directory, file.filename or "", content)
    except Exception as exc:
        raise _handle_error(exc) from exc


@router.delete("/files")
async def delete_llm_wiki_path(path: str = Query(min_length=1, max_length=1000), user: dict = Depends(require_admin)):
    try:
        return delete_path(path)
    except Exception as exc:
        raise _handle_error(exc) from exc


@router.post("/ingest")
async def ingest_llm_wiki_file(payload: LlmWikiIngestPayload, user: dict = Depends(require_admin)):
    try:
        source_path = validate_ingest_source(payload.path)
    except Exception as exc:
        raise _handle_error(exc) from exc

    async def event_stream():
        yield _sse_event("status", {"message": f"开始解析 {source_path}"})
        try:
            async for event_type, data in stream_agent_response(
                [{"role": "user", "content": f"ingest {source_path}"}],
                knowledge_base_ids=[],
            ):
                if event_type == "token":
                    yield _sse_event("token", {"content": str(data.get("content") or "")})
                elif event_type == "thinking":
                    yield _sse_event("thinking", {"content": str(data.get("content") or "")})
                elif event_type == "tool_result":
                    yield _sse_event("tool_result", data)
                elif event_type == "done":
                    yield _sse_event("done", {"content": str(data.get("content") or "")})
                    return
                elif event_type == "error":
                    yield _sse_event("error", {"message": str(data.get("message") or "解析失败")})
                    return
            yield _sse_event("done", {"content": ""})
        except Exception as exc:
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


@router.post("/workflow")
async def run_llm_wiki_workflow(payload: LlmWikiWorkflowPayload, user: dict = Depends(require_admin)):
    try:
        command, label = _workflow_command(payload)
    except Exception as exc:
        raise _handle_error(exc) from exc

    async def event_stream():
        output = ""
        yield _sse_event("status", {"message": f"开始执行：{label}"})
        yield _sse_event("status", {"message": "命令：" + " ".join(command)})
        try:
            async for chunk in _stream_process(command):
                output += chunk
                yield _sse_event("token", {"content": chunk})
            yield _sse_event("done", {"content": output})
        except Exception as exc:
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
