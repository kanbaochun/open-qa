from __future__ import annotations

import shutil
from pathlib import Path, PurePosixPath
from typing import Any


LLM_WIKI_DIR = Path(__file__).resolve().parents[2] / "data" / "llm-wiki"
LLM_WIKI_SKILL_SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "data" / "agent-skills" / "llm-wiki" / "scripts"
LLM_WIKI_ALLOWED_ROOTS = ("raw", "wiki", "graph", "tools")
MAX_TEXT_FILE_SIZE = 2 * 1024 * 1024
LLM_WIKI_TOOL_SCRIPTS = ("health.py", "build_graph.py", "ingest.py", "query.py", "lint.py", "file_to_md.py")


class LlmWikiError(ValueError):
    pass


def ensure_llm_wiki_dirs() -> None:
    LLM_WIKI_DIR.mkdir(parents=True, exist_ok=True)
    for root in LLM_WIKI_ALLOWED_ROOTS:
        (LLM_WIKI_DIR / root).mkdir(parents=True, exist_ok=True)
    sync_default_tools()


def sync_default_tools() -> None:
    tools_dir = LLM_WIKI_DIR / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)
    if not LLM_WIKI_SKILL_SCRIPTS_DIR.exists():
        return
    for script_name in LLM_WIKI_TOOL_SCRIPTS:
        source_path = LLM_WIKI_SKILL_SCRIPTS_DIR / script_name
        target_path = tools_dir / script_name
        if source_path.exists() and (
            not target_path.exists() or source_path.read_bytes() != target_path.read_bytes()
        ):
            shutil.copy2(source_path, target_path)


def _normalize_path(path: str) -> PurePosixPath:
    raw_path = str(path or "").strip().replace("\\", "/")
    if not raw_path:
        raise LlmWikiError("路径不能为空")
    posix_path = PurePosixPath(raw_path)
    if posix_path.is_absolute() or any(part in ("", ".", "..") for part in posix_path.parts):
        raise LlmWikiError("路径非法")
    if posix_path.parts[0] not in LLM_WIKI_ALLOWED_ROOTS:
        raise LlmWikiError("路径不在 LLM Wiki 管理目录内")
    return posix_path


def _safe_path(path: str, *, must_exist: bool = False) -> Path:
    ensure_llm_wiki_dirs()
    posix_path = _normalize_path(path)
    target_path = LLM_WIKI_DIR.joinpath(*posix_path.parts)
    check_path = target_path if must_exist else target_path.parent
    if check_path.exists():
        resolved = check_path.resolve()
    else:
        resolved = check_path
        while not resolved.exists() and resolved != resolved.parent:
            resolved = resolved.parent
        resolved = resolved.resolve()
    if resolved != LLM_WIKI_DIR.resolve() and LLM_WIKI_DIR.resolve() not in resolved.parents:
        raise LlmWikiError("路径不在 LLM Wiki 管理目录内")
    if target_path.is_symlink() or any(parent.is_symlink() for parent in target_path.parents if parent != LLM_WIKI_DIR.parent):
        raise LlmWikiError("不支持符号链接路径")
    if must_exist and not target_path.exists():
        raise FileNotFoundError("文件不存在")
    return target_path


def _relative(path: Path) -> str:
    return path.relative_to(LLM_WIKI_DIR).as_posix()


def _is_probably_text(path: Path) -> bool:
    if path.stat().st_size > MAX_TEXT_FILE_SIZE:
        return False
    try:
        path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _node(path: Path) -> dict[str, Any]:
    stat = path.stat()
    is_dir = path.is_dir()
    return {
        "name": path.name,
        "path": _relative(path),
        "type": "directory" if is_dir else "file",
        "size": 0 if is_dir else stat.st_size,
        "modified_at": stat.st_mtime,
        "editable": False if is_dir else _is_probably_text(path),
        "children": [] if is_dir else None,
    }


def list_tree() -> list[dict[str, Any]]:
    ensure_llm_wiki_dirs()

    def walk(path: Path) -> dict[str, Any]:
        node = _node(path)
        if path.is_dir():
            children = [
                walk(child)
                for child in sorted(path.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower()))
                if not child.is_symlink()
            ]
            node["children"] = children
        return node

    return [walk(LLM_WIKI_DIR / root) for root in LLM_WIKI_ALLOWED_ROOTS]


def read_file(path: str) -> dict[str, Any]:
    target_path = _safe_path(path, must_exist=True)
    if not target_path.is_file():
        raise LlmWikiError("只能读取文件")
    stat = target_path.stat()
    editable = _is_probably_text(target_path)
    content = target_path.read_text(encoding="utf-8") if editable else ""
    return {
        "path": _relative(target_path),
        "name": target_path.name,
        "type": "file",
        "size": stat.st_size,
        "modified_at": stat.st_mtime,
        "editable": editable,
        "content": content,
    }


def validate_ingest_source(path: str) -> str:
    posix_path = _normalize_path(path)
    if posix_path.parts[0] != "raw":
        raise LlmWikiError("只能解析 raw/ 目录下的源文件")
    target_path = _safe_path(posix_path.as_posix(), must_exist=True)
    if not target_path.is_file():
        raise LlmWikiError("只能解析文件")
    return _relative(target_path)


def write_file(path: str, content: str, *, overwrite: bool = True) -> dict[str, Any]:
    target_path = _safe_path(path)
    if target_path.exists() and target_path.is_dir():
        raise LlmWikiError("不能把目录保存为文件")
    if target_path.exists() and not overwrite:
        raise LlmWikiError("文件已存在")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(content, encoding="utf-8")
    return read_file(_relative(target_path))


def create_directory(path: str) -> dict[str, Any]:
    target_path = _safe_path(path)
    if target_path.exists() and not target_path.is_dir():
        raise LlmWikiError("同名文件已存在")
    target_path.mkdir(parents=True, exist_ok=True)
    return _node(target_path)


def save_upload(directory: str, filename: str, content: bytes) -> dict[str, Any]:
    safe_name = PurePosixPath(str(filename or "").replace("\\", "/")).name
    if not safe_name or safe_name in {".", ".."}:
        raise LlmWikiError("文件名非法")
    directory_path = _safe_path(directory)
    if directory_path.exists() and not directory_path.is_dir():
        raise LlmWikiError("上传目标必须是目录")
    directory_path.mkdir(parents=True, exist_ok=True)
    target_path = directory_path / safe_name
    _safe_path(_relative(target_path))
    target_path.write_bytes(content)
    return _node(target_path)


def delete_path(path: str) -> dict[str, bool]:
    target_path = _safe_path(path, must_exist=True)
    if target_path.is_dir():
        try:
            target_path.rmdir()
        except OSError as exc:
            raise LlmWikiError("只能删除空目录") from exc
    else:
        target_path.unlink()
    return {"ok": True}


def reset_llm_wiki_dir() -> None:
    if LLM_WIKI_DIR.exists():
        shutil.rmtree(LLM_WIKI_DIR)
    ensure_llm_wiki_dirs()
