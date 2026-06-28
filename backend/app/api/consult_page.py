from __future__ import annotations

import json
import logging
from copy import deepcopy
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from starlette.responses import FileResponse

from app.core.minio_storage import upload_image_bytes
from app.core.security import require_permission
from app.models.base import async_session
from app.models.consult_page import ConsultPageConfig
from app.schemas.agent_prompt import DEFAULT_AGENT_PROMPTS

router = APIRouter(prefix="/api/consult-page", tags=["consult-page"])
logger = logging.getLogger(__name__)

CONFIG_KEY = "default"
ASSET_DIR = Path(__file__).resolve().parents[2] / "data" / "consult-assets"
CONFIG_FILE = Path(__file__).resolve().parents[2] / "data" / "consult-page-config.json"
MAX_ASSET_SIZE = 2 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/svg+xml": ".svg",
}

DEFAULT_ROBOT_CONFIG: dict[str, Any] = {
    "id": "default",
    "name": "智答精灵",
    "enabled": True,
    "knowledgeBaseIds": [],
    "questionsEnabled": True,
    "toolsEnabled": True,
    "brand": {
        "name": "智答精灵",
        "subtitle": "重庆智能服务专家",
        "assistantName": "智答精灵",
        "logoText": "",
        "logoUrl": "",
    },
    "welcome": {
        "titlePrefix": "Hi~,我是",
        "highlight": "智答精灵助手",
        "description": "智能服务专家全新升级！基于智采大模型的政府采购知识小能手，帮您快速解决采购难题！",
        "imageUrl": "",
    },
    "questions": [
        "如何成为重庆网上货物超市供应商？",
        "如何上架网超商品？",
        "忘记账号/密码怎么办？",
        "如何查找/选择商品类目？",
        "重庆网上货物超市（政采）市本级直购业务为...",
        "重庆乐采云业务咨询",
        "网超商品审核说明",
        "如何关联岗位权限？",
        "供应商如何参与协议供货？",
        "采购人如何发起询价？",
    ],
    "tools": [
        {"title": "账号获取", "iconName": "account", "iconUrl": "", "actionType": "message", "prompt": "如何获取或找回采购平台账号？", "linkUrl": "", "tone": "green"},
        {"title": "忘记密码", "iconName": "lock", "iconUrl": "", "actionType": "message", "prompt": "忘记账号或密码怎么办？", "linkUrl": "", "tone": "orange"},
        {"title": "自助工具", "iconName": "tool", "iconUrl": "", "actionType": "message", "prompt": "请介绍可以自助办理的采购平台工具", "linkUrl": "", "tone": "purple"},
        {"title": "工单查询", "iconName": "ticket", "iconUrl": "", "actionType": "message", "prompt": "如何查询我的工单处理进度？", "linkUrl": "", "tone": "blue"},
        {"title": "直播答疑", "iconName": "play", "iconUrl": "", "actionType": "message", "prompt": "在哪里查看平台操作直播答疑？", "linkUrl": "", "tone": "yellow"},
        {"title": "意见反馈", "iconName": "feedback", "iconUrl": "", "actionType": "message", "prompt": "我想提交意见反馈，应该怎么做？", "linkUrl": "", "tone": "green"},
        {"title": "询价", "iconName": "search", "iconUrl": "", "actionType": "message", "prompt": "采购人如何发起询价？", "linkUrl": "", "tone": "orange"},
        {"title": "协议供货", "iconName": "link", "iconUrl": "", "actionType": "message", "prompt": "供应商如何参与协议供货？", "linkUrl": "", "tone": "purple"},
        {"title": "报错反馈", "iconName": "alert", "iconUrl": "", "actionType": "message", "prompt": "系统报错时如何反馈给平台？", "linkUrl": "", "tone": "blue"},
    ],
    "modes": [
        {"label": "平台操作咨询", "value": "platform", "placeholder": "请输入采购平台操作相关的问题，如：怎么上架商品？"},
        {"label": "政策问题咨询", "value": "policy", "placeholder": "请输入政府采购政策相关的问题"},
    ],
    "sensitiveWord": {
        "enabled": False,
        "wordSetIds": [],
        "replyText": "很抱歉，您的问题包含暂不支持处理的内容。请调整表述后重新提问。",
    },
    "prompts": DEFAULT_AGENT_PROMPTS,
    "footerText": "内容由AI生成，仅提供辅助服务和参考，本技术由 智采大模型 提供",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "defaultRobotId": "default",
    "robots": [DEFAULT_ROBOT_CONFIG],
}


class ConsultPageConfigPayload(BaseModel):
    id: str = ""
    name: str = ""
    enabled: bool = True
    knowledgeBaseIds: list[int] = Field(default_factory=list)
    questionsEnabled: bool = True
    toolsEnabled: bool = True
    brand: dict[str, Any] = Field(default_factory=dict)
    welcome: dict[str, Any] = Field(default_factory=dict)
    questions: list[str] = Field(default_factory=list)
    tools: list[dict[str, Any]] = Field(default_factory=list)
    modes: list[dict[str, Any]] = Field(default_factory=list)
    sensitiveWord: dict[str, Any] = Field(default_factory=dict)
    prompts: dict[str, str] = Field(default_factory=dict)
    footerText: str = ""


class RobotConfigCollectionPayload(BaseModel):
    defaultRobotId: str = ""
    robots: list[ConsultPageConfigPayload] = Field(default_factory=list)


def _merge_robot_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    config = deepcopy(DEFAULT_ROBOT_CONFIG)
    if not raw:
        return config

    for key, value in raw.items():
        if isinstance(config.get(key), dict) and isinstance(value, dict):
            config[key].update(value)
        elif value not in (None, ""):
            config[key] = value
    config["prompts"] = _merge_prompt_config(config.get("prompts"))
    config["sensitiveWord"] = _merge_sensitive_word_config(config.get("sensitiveWord"))
    return config


def _merge_prompt_config(raw: dict[str, Any] | None) -> dict[str, str]:
    prompts = deepcopy(DEFAULT_AGENT_PROMPTS)
    if not isinstance(raw, dict):
        return prompts
    for key in prompts:
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            prompts[key] = value
    return prompts


def _merge_sensitive_word_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    base = deepcopy(DEFAULT_ROBOT_CONFIG["sensitiveWord"])
    if not isinstance(raw, dict):
        return base
    base["enabled"] = bool(raw.get("enabled", base["enabled"]))
    word_set_ids: list[int] = []
    for item in raw.get("wordSetIds", []):
        try:
            parsed = int(item)
        except (TypeError, ValueError):
            continue
        if parsed > 0 and parsed not in word_set_ids:
            word_set_ids.append(parsed)
    base["wordSetIds"] = word_set_ids
    reply_text = str(raw.get("replyText") or "").strip()
    if reply_text:
        base["replyText"] = reply_text[:500]
    return base


def _normalize_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return deepcopy(DEFAULT_CONFIG)

    if isinstance(raw.get("robots"), list):
        robots = [
            _merge_robot_config(item)
            for item in raw.get("robots", [])
            if isinstance(item, dict)
        ]
        if not robots:
            robots = [deepcopy(DEFAULT_ROBOT_CONFIG)]
        default_robot_id = str(raw.get("defaultRobotId") or robots[0]["id"]).strip() or robots[0]["id"]
        if not any(robot.get("id") == default_robot_id for robot in robots):
            default_robot_id = robots[0]["id"]
        return {"defaultRobotId": default_robot_id, "robots": robots}

    robot = _merge_robot_config(raw)
    robot["id"] = str(raw.get("id") or "default").strip() or "default"
    robot["name"] = str(raw.get("name") or robot.get("brand", {}).get("name") or "智答精灵").strip()
    return {"defaultRobotId": robot["id"], "robots": [robot]}


def _clean_robot_config(payload: ConsultPageConfigPayload, fallback_id: str = "") -> dict[str, Any]:
    config = payload.model_dump()
    config["id"] = str(config.get("id") or fallback_id).strip() or uuid4().hex[:12]
    config["name"] = str(config.get("name") or config.get("brand", {}).get("name") or "未命名机器人").strip()[:40]
    config["enabled"] = bool(config.get("enabled", True))
    config["questionsEnabled"] = bool(config.get("questionsEnabled", True))
    config["toolsEnabled"] = bool(config.get("toolsEnabled", True))
    knowledge_base_ids = []
    for item in config.get("knowledgeBaseIds", []):
        try:
            parsed = int(item)
        except (TypeError, ValueError):
            continue
        if parsed > 0 and parsed not in knowledge_base_ids:
            knowledge_base_ids.append(parsed)
    config["knowledgeBaseIds"] = knowledge_base_ids
    config["questions"] = [item.strip() for item in config["questions"] if item.strip()]

    tools = []
    for item in config["tools"]:
        title = str(item.get("title", "")).strip()
        if not title:
            continue
        action_type = str(item.get("actionType", "message")).strip()
        if action_type not in {"message", "link"}:
            action_type = "message"
        prompt = str(item.get("prompt", "")).strip() or title
        link_url = str(item.get("linkUrl", "")).strip()
        tools.append(
            {
                "title": title,
                "iconName": str(item.get("iconName", "account")).strip() or "account",
                "iconUrl": str(item.get("iconUrl", "")).strip(),
                "actionType": action_type,
                "prompt": prompt,
                "linkUrl": link_url,
                "tone": str(item.get("tone", "blue")).strip() or "blue",
            }
        )
    config["tools"] = tools

    modes = []
    for item in config["modes"]:
        label = str(item.get("label", "")).strip()
        value = str(item.get("value", "")).strip()
        if not label or not value:
            continue
        modes.append(
            {
                "label": label,
                "value": value,
                "placeholder": str(item.get("placeholder", "")).strip(),
            }
        )
    config["modes"] = modes
    config["prompts"] = _merge_prompt_config(config.get("prompts"))
    config["sensitiveWord"] = _merge_sensitive_word_config(config.get("sensitiveWord"))
    footer_text = str(config.get("footerText", "")).strip()[:100]
    merged = _merge_robot_config(config)
    merged["footerText"] = footer_text
    return merged


def _clean_config(payload: ConsultPageConfigPayload) -> dict[str, Any]:
    robot = _clean_robot_config(payload, "default")
    return {"defaultRobotId": robot["id"], "robots": [robot]}


def _clean_collection(payload: RobotConfigCollectionPayload) -> dict[str, Any]:
    robots = []
    used_ids = set()
    for index, item in enumerate(payload.robots):
        fallback_id = f"robot_{index + 1}"
        robot = _clean_robot_config(item, fallback_id)
        base_id = robot["id"]
        suffix = 2
        while robot["id"] in used_ids:
            robot["id"] = f"{base_id}_{suffix}"
            suffix += 1
        used_ids.add(robot["id"])
        robots.append(robot)

    if not robots:
        robots = [deepcopy(DEFAULT_ROBOT_CONFIG)]

    default_robot_id = str(payload.defaultRobotId or robots[0]["id"]).strip()
    if not any(robot["id"] == default_robot_id for robot in robots):
        enabled_robot = next((robot for robot in robots if robot.get("enabled", True)), None)
        default_robot_id = (enabled_robot or robots[0])["id"]

    return {"defaultRobotId": default_robot_id, "robots": robots}


def _select_robot_config(config: dict[str, Any], robot_id: str | None = None) -> dict[str, Any]:
    normalized = _normalize_config(config)
    robots = normalized["robots"]
    target_id = str(robot_id or normalized["defaultRobotId"] or "").strip()
    target = next((robot for robot in robots if robot.get("id") == target_id), None)
    if not target or not target.get("enabled", True):
        target = next((robot for robot in robots if robot.get("enabled", True)), None) or robots[0]
    return _merge_robot_config(target)


async def get_robot_prompt_config(robot_id: str | None = None) -> dict[str, str]:
    try:
        db_config = await _load_db_config()
        if db_config:
            robot = _select_robot_config(db_config, robot_id)
            return _merge_prompt_config(robot.get("prompts"))
    except Exception:
        logger.warning("Database unavailable for robot prompts, using file fallback")

    robot = _select_robot_config(_normalize_config(_load_file_config()), robot_id)
    return _merge_prompt_config(robot.get("prompts"))


async def get_robot_sensitive_word_config(robot_id: str | None = None) -> dict[str, Any]:
    try:
        db_config = await _load_db_config()
        if db_config:
            robot = _select_robot_config(db_config, robot_id)
            return _merge_sensitive_word_config(robot.get("sensitiveWord"))
    except Exception:
        logger.warning("Database unavailable for robot sensitive word config, using file fallback")

    robot = _select_robot_config(_normalize_config(_load_file_config()), robot_id)
    return _merge_sensitive_word_config(robot.get("sensitiveWord"))


def _asset_path(filename: str) -> Path:
    if "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="文件名不合法")
    return ASSET_DIR / filename


def _load_file_config() -> dict[str, Any] | None:
    if not CONFIG_FILE.exists():
        return None
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.exception("Failed to load consult page config file")
        return None


def _save_file_config(config: dict[str, Any]) -> None:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


async def _load_db_config() -> dict[str, Any] | None:
    async with async_session() as session:
        result = await session.execute(
            select(ConsultPageConfig).where(ConsultPageConfig.key == CONFIG_KEY)
        )
        item = result.scalar_one_or_none()
        return item.config if item else None


async def _save_db_config(config: dict[str, Any]) -> None:
    async with async_session() as session:
        result = await session.execute(
            select(ConsultPageConfig).where(ConsultPageConfig.key == CONFIG_KEY)
        )
        item = result.scalar_one_or_none()
        if item:
            item.config = config
        else:
            session.add(ConsultPageConfig(key=CONFIG_KEY, config=config))
        await session.commit()


@router.get("/config")
async def get_consult_page_config(robot_id: str | None = None):
    try:
        db_config = await _load_db_config()
        if db_config:
            config = _normalize_config(db_config)
            _save_file_config(config)
            return _select_robot_config(config, robot_id)
    except Exception:
        logger.warning("Database unavailable for consult page config, using file fallback")

    return _select_robot_config(_normalize_config(_load_file_config()), robot_id)


@router.get("/robots-config")
async def get_robot_config_collection(user: dict = Depends(require_permission("robot:config"))):
    try:
        db_config = await _load_db_config()
        if db_config:
            config = _normalize_config(db_config)
            _save_file_config(config)
            return config
    except Exception:
        logger.warning("Database unavailable for robot config, using file fallback")

    return _normalize_config(_load_file_config())


@router.put("/config")
async def update_consult_page_config(
    payload: ConsultPageConfigPayload,
    user: dict = Depends(require_permission("robot:config:update")),
):
    config = _clean_config(payload)
    try:
        await _save_db_config(config)
    except Exception:
        logger.warning("Database unavailable for consult page config, saved to file fallback")
    _save_file_config(config)
    return config


@router.put("/robots-config")
async def update_robot_config_collection(
    payload: RobotConfigCollectionPayload,
    user: dict = Depends(require_permission("robot:config:update")),
):
    config = _clean_collection(payload)
    try:
        await _save_db_config(config)
    except Exception:
        logger.warning("Database unavailable for robot config, saved to file fallback")
    _save_file_config(config)
    return config


@router.post("/assets")
async def upload_consult_page_asset(
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("robot:asset:upload")),
):
    suffix = ALLOWED_IMAGE_TYPES.get(file.content_type or "")
    if not suffix:
        raise HTTPException(status_code=400, detail="仅支持 png、jpg、webp、gif、svg 图片")

    content = await file.read()
    if len(content) > MAX_ASSET_SIZE:
        raise HTTPException(status_code=400, detail="图片大小不能超过 2MB")

    try:
        url = upload_image_bytes(
            content=content,
            extension=suffix,
            content_type=file.content_type or "application/octet-stream",
            folder="consult-assets",
            filename=file.filename,
        )
        return {"url": url}
    except Exception:
        logger.exception("Failed to upload consult page asset to MinIO")
        raise HTTPException(status_code=500, detail="图片上传失败")


@router.get("/assets/{filename}")
async def get_consult_page_asset(filename: str):
    path = _asset_path(filename)
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="图片不存在")
    return FileResponse(path)
