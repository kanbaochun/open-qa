from __future__ import annotations

import json
import logging
from copy import deepcopy
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, or_, select
from starlette.responses import FileResponse

from app.config import settings
from app.core.minio_storage import upload_image_bytes
from app.core.security import require_permission
from app.models.base import async_session
from app.models.chat import ConsultationMetric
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

def _settings_model_config(model_type: str = "text", include_api_key: bool = False) -> dict[str, Any]:
    normalized_type = "multimodal" if model_type == "multimodal" else "text"
    if normalized_type == "multimodal":
        api_key = (settings.LLM_MULTIMODAL_API_KEY or settings.LLM_API_KEY).strip()
        return {
            "protocol": "openai",
            "baseUrl": (settings.LLM_MULTIMODAL_BASE_URL or settings.LLM_BASE_URL).strip(),
            "model": settings.LLM_MULTIMODAL_MODEL.strip(),
            "apiKey": api_key if include_api_key else "",
            "modelType": "multimodal",
        }
    api_key = (settings.LLM_TEXT_API_KEY or settings.LLM_API_KEY).strip()
    return {
        "protocol": "openai",
        "baseUrl": (settings.LLM_TEXT_BASE_URL or settings.LLM_BASE_URL).strip(),
        "model": (settings.LLM_TEXT_MODEL or settings.LLM_MODEL).strip(),
        "apiKey": api_key if include_api_key else "",
        "modelType": "text",
    }


DEFAULT_MODEL_CONFIG: dict[str, Any] = {
    "text": _settings_model_config("text"),
    "multimodal": _settings_model_config("multimodal"),
}

DEFAULT_ROBOT_CONFIG: dict[str, Any] = {
    "id": "default",
    "name": "智答精灵",
    "enabled": True,
    "visibilityMode": "all",
    "visibleUserIds": [],
    "knowledgeBaseIds": [],
    "hotQuestionsEnabled": True,
    "hotQuestionsAutoRecommend": False,
    "questionsEnabled": True,
    "toolsEnabled": True,
    "voiceInputEnabled": True,
    "inputPlaceholder": "请输入您需要咨询的问题",
    "brand": {
        "name": "智答精灵",
        "subtitle": "军队采购智能服务助手",
        "assistantName": "智答精灵",
        "logoText": "",
        "logoUrl": "",
    },
    "welcome": {
        "titlePrefix": "Hi~,我是",
        "highlight": "智答精灵助手",
        "description": "面向军队采购业务场景，提供政策制度、平台操作、供应商服务和采购流程问答支持。",
        "imageUrl": "",
    },
    "questions": [
        "军队采购平台账号如何注册或找回？",
        "采购单位如何完成账号认证和权限配置？",
        "供应商如何申请入库并维护企业信息？",
        "如何查询军队采购公告和采购需求？",
        "供应商如何报名参与采购项目？",
        "如何下载采购文件并提交响应文件？",
        "投标保证金如何缴纳、退还和查询？",
        "CA证书或电子签章无法使用怎么办？",
        "如何查询评审结果、中标公告和合同信息？",
        "对采购结果有疑问时如何提出质疑或投诉？",
    ],
    "hotQuestions": [
        {"text": "军队采购平台账号如何注册或找回？", "recommended": False},
        {"text": "供应商如何申请入库并维护企业信息？", "recommended": False},
        {"text": "如何查询军队采购公告和采购需求？", "recommended": False},
        {"text": "供应商如何报名参与采购项目？", "recommended": False},
        {"text": "投标保证金如何缴纳、退还和查询？", "recommended": False},
        {"text": "对采购结果有疑问时如何提出质疑或投诉？", "recommended": False},
    ],
    "tools": [
        {"title": "账号登录", "iconName": "account", "iconUrl": "", "actionType": "message", "prompt": "军队采购平台账号如何注册、登录或找回？", "linkUrl": "", "tone": "green"},
        {"title": "密码重置", "iconName": "lock", "iconUrl": "", "actionType": "message", "prompt": "忘记军队采购平台账号或密码怎么办？", "linkUrl": "", "tone": "orange"},
        {"title": "供应商入库", "iconName": "tool", "iconUrl": "", "actionType": "message", "prompt": "供应商如何申请入库并维护企业信息？", "linkUrl": "", "tone": "purple"},
        {"title": "公告查询", "iconName": "ticket", "iconUrl": "", "actionType": "message", "prompt": "如何查询军队采购公告和采购需求？", "linkUrl": "", "tone": "blue"},
        {"title": "文件下载", "iconName": "play", "iconUrl": "", "actionType": "message", "prompt": "如何下载采购文件并提交响应文件？", "linkUrl": "", "tone": "yellow"},
        {"title": "质疑投诉", "iconName": "feedback", "iconUrl": "", "actionType": "message", "prompt": "对军队采购结果有疑问时如何提出质疑或投诉？", "linkUrl": "", "tone": "green"},
        {"title": "项目报名", "iconName": "search", "iconUrl": "", "actionType": "message", "prompt": "供应商如何报名参与军队采购项目？", "linkUrl": "", "tone": "orange"},
        {"title": "保证金", "iconName": "link", "iconUrl": "", "actionType": "message", "prompt": "投标保证金如何缴纳、退还和查询？", "linkUrl": "", "tone": "purple"},
        {"title": "系统报错", "iconName": "alert", "iconUrl": "", "actionType": "message", "prompt": "军队采购平台系统报错时如何反馈处理？", "linkUrl": "", "tone": "blue"},
    ],
    "modes": [
        {"label": "平台操作咨询", "value": "platform", "placeholder": "请输入军队采购平台操作相关的问题，如：如何报名项目？"},
        {"label": "政策制度咨询", "value": "policy", "placeholder": "请输入军队采购政策制度相关的问题"},
    ],
    "sensitiveWord": {
        "enabled": False,
        "wordSetIds": [],
        "replyText": "很抱歉，您的问题包含暂不支持处理的内容。请调整表述后重新提问。",
    },
    "modelConfig": DEFAULT_MODEL_CONFIG,
    "prompts": DEFAULT_AGENT_PROMPTS,
    "footerText": "内容由AI生成，仅提供辅助服务和参考，本技术由 智采大模型 提供",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "defaultRobotId": "default",
    "robots": [DEFAULT_ROBOT_CONFIG],
}

LEGACY_DEFAULT_BRAND_SUBTITLE = "重庆智能服务专家"
LEGACY_DEFAULT_WELCOME_DESCRIPTION = "智能服务专家全新升级！基于智采大模型的政府采购知识小能手，帮您快速解决采购难题！"
LEGACY_DEFAULT_QUESTIONS = [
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
]
LEGACY_DEFAULT_TOOL_TITLES = [
    "账号获取",
    "忘记密码",
    "自助工具",
    "工单查询",
    "直播答疑",
    "意见反馈",
    "询价",
    "协议供货",
    "报错反馈",
]


class ConsultPageConfigPayload(BaseModel):
    id: str = ""
    name: str = ""
    enabled: bool = True
    visibilityMode: str = "all"
    visibleUserIds: list[int] = Field(default_factory=list)
    knowledgeBaseIds: list[int] = Field(default_factory=list)
    hotQuestionsEnabled: bool = True
    hotQuestionsAutoRecommend: bool = False
    questionsEnabled: bool = True
    toolsEnabled: bool = True
    voiceInputEnabled: bool = True
    inputPlaceholder: str = "请输入您需要咨询的问题"
    brand: dict[str, Any] = Field(default_factory=dict)
    welcome: dict[str, Any] = Field(default_factory=dict)
    hotQuestions: list[Any] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    tools: list[dict[str, Any]] = Field(default_factory=list)
    modes: list[dict[str, Any]] = Field(default_factory=list)
    sensitiveWord: dict[str, Any] = Field(default_factory=dict)
    modelConfig: dict[str, Any] = Field(default_factory=dict)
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
    if "hotQuestions" not in raw and isinstance(raw.get("questions"), list):
        config["hotQuestions"] = deepcopy(raw["questions"])
    config["hotQuestions"] = _normalize_hot_questions(config.get("hotQuestions"))
    config["prompts"] = _merge_prompt_config(config.get("prompts"))
    config["sensitiveWord"] = _merge_sensitive_word_config(config.get("sensitiveWord"))
    config["modelConfig"] = _merge_model_configs(config.get("modelConfig"))
    config["visibilityMode"] = "custom" if config.get("visibilityMode") == "custom" else "all"
    config["visibleUserIds"] = (
        _normalize_visible_user_ids(config.get("visibleUserIds", []))
        if config["visibilityMode"] == "custom"
        else []
    )
    _upgrade_legacy_default_copy(config)
    return config


def _normalize_visible_user_ids(raw: Any) -> list[int]:
    if not isinstance(raw, list):
        return []
    result: list[int] = []
    for item in raw:
        try:
            parsed = int(item)
        except (TypeError, ValueError):
            continue
        if parsed > 0 and parsed not in result:
            result.append(parsed)
    return result


def _is_robot_visible_to_user(robot: dict[str, Any], user: dict) -> bool:
    if user.get("is_super_admin"):
        return True
    if robot.get("visibilityMode", "all") != "custom":
        return True
    return int(user.get("id") or 0) in _normalize_visible_user_ids(robot.get("visibleUserIds", []))


def _visible_robot_collection(config: dict[str, Any], user: dict) -> dict[str, Any]:
    normalized = _normalize_config(config)
    robots = [robot for robot in normalized["robots"] if _is_robot_visible_to_user(robot, user)]
    default_robot_id = str(normalized.get("defaultRobotId") or "").strip()
    if robots and not any(robot.get("id") == default_robot_id for robot in robots):
        enabled_robot = next((robot for robot in robots if robot.get("enabled", True)), None)
        default_robot_id = (enabled_robot or robots[0])["id"]
    return {"defaultRobotId": default_robot_id if robots else "", "robots": robots}


def _merge_hidden_robots_for_user(
    existing_config: dict[str, Any],
    submitted_config: dict[str, Any],
    user: dict,
) -> dict[str, Any]:
    if user.get("is_super_admin"):
        return submitted_config

    existing = _normalize_config(existing_config)
    hidden_robots = [robot for robot in existing["robots"] if not _is_robot_visible_to_user(robot, user)]
    if not hidden_robots:
        return submitted_config

    submitted_ids = {robot["id"] for robot in submitted_config["robots"]}
    robots = submitted_config["robots"] + [robot for robot in hidden_robots if robot["id"] not in submitted_ids]
    default_robot_id = submitted_config.get("defaultRobotId") or existing.get("defaultRobotId") or ""
    if not any(robot["id"] == default_robot_id for robot in robots):
        default_robot_id = robots[0]["id"] if robots else ""
    return {"defaultRobotId": default_robot_id, "robots": robots}


def _normalize_hot_questions(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raw = DEFAULT_ROBOT_CONFIG["hotQuestions"]

    result: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str):
            text = item.strip()
            recommended = False
        elif isinstance(item, dict):
            text = str(item.get("text") or item.get("question") or item.get("title") or "").strip()
            recommended = item.get("recommended") is True
        else:
            continue
        if not text:
            continue
        result.append({"text": text[:80], "recommended": recommended})
        if len(result) >= 48:
            break
    return result


def _upgrade_legacy_default_copy(config: dict[str, Any]) -> None:
    brand = config.get("brand")
    if isinstance(brand, dict) and brand.get("subtitle") == LEGACY_DEFAULT_BRAND_SUBTITLE:
        brand["subtitle"] = DEFAULT_ROBOT_CONFIG["brand"]["subtitle"]

    welcome = config.get("welcome")
    if isinstance(welcome, dict) and welcome.get("description") == LEGACY_DEFAULT_WELCOME_DESCRIPTION:
        welcome["description"] = DEFAULT_ROBOT_CONFIG["welcome"]["description"]

    questions = config.get("questions")
    if questions == LEGACY_DEFAULT_QUESTIONS or any("重庆" in str(item) or "乐采云" in str(item) for item in questions or []):
        config["questions"] = deepcopy(DEFAULT_ROBOT_CONFIG["questions"])

    tools = config.get("tools")
    if isinstance(tools, list) and [str(item.get("title") or "") for item in tools if isinstance(item, dict)] == LEGACY_DEFAULT_TOOL_TITLES:
        config["tools"] = deepcopy(DEFAULT_ROBOT_CONFIG["tools"])

    modes = config.get("modes")
    if isinstance(modes, list):
        for item in modes:
            if not isinstance(item, dict):
                continue
            placeholder = str(item.get("placeholder") or "")
            if "政府采购" in placeholder or "怎么上架商品" in placeholder:
                value = str(item.get("value") or "")
                replacement = next(
                    (mode for mode in DEFAULT_ROBOT_CONFIG["modes"] if mode["value"] == value),
                    None,
                )
                if replacement:
                    item.update(replacement)

    prompts = config.get("prompts")
    if isinstance(prompts, dict):
        answer = str(prompts.get("answer") or "")
        if "政采云知识问答助手" in answer:
            prompts["answer"] = answer.replace("政采云知识问答助手", "军队采购智能问答助手").replace(
                "你是军队采购智能问答助手，负责基于知识库检索结果回答用户问题。",
                "你是军队采购智能问答助手，负责基于知识库检索结果回答用户关于军队采购政策制度、平台操作、供应商服务和采购流程的问题。",
            )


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


def _merge_model_config(
    raw: dict[str, Any] | None,
    preferred_model_type: str | None = None,
    include_settings_api_key: bool = False,
) -> dict[str, Any]:
    requested_type = "multimodal" if preferred_model_type == "multimodal" else "text"
    base = _settings_model_config(requested_type, include_settings_api_key)
    has_raw_config = isinstance(raw, dict) and bool(raw)
    if not has_raw_config:
        return base

    raw_model_type = str(raw.get("modelType") or raw.get("model_type") or "").strip().lower()
    if preferred_model_type and raw_model_type and raw_model_type != requested_type:
        return base

    base = _settings_model_config(
        raw_model_type if raw_model_type in {"text", "multimodal"} else requested_type,
        include_settings_api_key,
    )
    if not isinstance(raw, dict):
        return base

    protocol = str(raw.get("protocol") or base["protocol"]).strip().lower()
    if protocol not in {"openai", "openai-compatible", "dashscope-compatible", "anthropic"}:
        protocol = base["protocol"]
    base["protocol"] = protocol

    base_url = str(raw.get("baseUrl") or raw.get("base_url") or base["baseUrl"]).strip()
    model = str(raw.get("model") or raw.get("modelName") or base["model"]).strip()
    api_key = str(raw.get("apiKey") or raw.get("api_key") or "").strip()
    model_type = str(raw.get("modelType") or raw.get("model_type") or base["modelType"]).strip().lower()

    base["baseUrl"] = base_url[:1000] if protocol == "anthropic" else (base_url[:1000] or base["baseUrl"])
    base["model"] = model[:200] or base["model"]
    base["apiKey"] = api_key[:1000] or base["apiKey"]
    base["modelType"] = model_type if model_type in {"text", "multimodal"} else base["modelType"]
    return base


def _merge_model_configs(
    raw: dict[str, Any] | None,
    include_settings_api_key: bool = False,
) -> dict[str, Any]:
    base = {
        "text": _settings_model_config("text", include_settings_api_key),
        "multimodal": _settings_model_config("multimodal", include_settings_api_key),
    }
    if not isinstance(raw, dict) or not raw:
        return base

    has_nested_config = isinstance(raw.get("text"), dict) or isinstance(raw.get("multimodal"), dict)
    if has_nested_config:
        base["text"] = _merge_model_config(raw.get("text"), "text", include_settings_api_key)
        base["multimodal"] = _merge_model_config(raw.get("multimodal"), "multimodal", include_settings_api_key)
        return base

    legacy_type = str(raw.get("modelType") or raw.get("model_type") or "text").strip().lower()
    if legacy_type == "multimodal":
        base["multimodal"] = _merge_model_config(raw, "multimodal", include_settings_api_key)
    else:
        base["text"] = _merge_model_config(raw, "text", include_settings_api_key)
    return base


def _select_model_config(
    raw: dict[str, Any] | None,
    model_type: str = "text",
    include_settings_api_key: bool = False,
) -> dict[str, Any]:
    normalized_type = "multimodal" if model_type == "multimodal" else "text"
    if isinstance(raw, dict) and (isinstance(raw.get("text"), dict) or isinstance(raw.get("multimodal"), dict)):
        return _merge_model_config(raw.get(normalized_type), normalized_type, include_settings_api_key)
    return _merge_model_config(raw, normalized_type, include_settings_api_key)


def _public_robot_config(config: dict[str, Any]) -> dict[str, Any]:
    public_config = deepcopy(config)
    model_config = public_config.get("modelConfig")
    if isinstance(model_config, dict):
        if isinstance(model_config.get("text"), dict) or isinstance(model_config.get("multimodal"), dict):
            for item in (model_config.get("text"), model_config.get("multimodal")):
                if isinstance(item, dict):
                    item["apiKey"] = ""
        else:
            model_config["apiKey"] = ""
    return public_config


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
    config["hotQuestionsEnabled"] = bool(config.get("hotQuestionsEnabled", True))
    config["hotQuestionsAutoRecommend"] = bool(config.get("hotQuestionsAutoRecommend", False))
    config["questionsEnabled"] = bool(config.get("questionsEnabled", True))
    config["toolsEnabled"] = bool(config.get("toolsEnabled", True))
    config["voiceInputEnabled"] = bool(config.get("voiceInputEnabled", True))
    config["inputPlaceholder"] = (
        str(config.get("inputPlaceholder") or DEFAULT_ROBOT_CONFIG["inputPlaceholder"]).strip()
        or DEFAULT_ROBOT_CONFIG["inputPlaceholder"]
    )[:80]
    knowledge_base_ids = []
    for item in config.get("knowledgeBaseIds", []):
        try:
            parsed = int(item)
        except (TypeError, ValueError):
            continue
        if parsed > 0 and parsed not in knowledge_base_ids:
            knowledge_base_ids.append(parsed)
    config["knowledgeBaseIds"] = knowledge_base_ids
    visibility_mode = str(config.get("visibilityMode") or "all").strip()
    config["visibilityMode"] = "custom" if visibility_mode == "custom" else "all"
    config["visibleUserIds"] = (
        _normalize_visible_user_ids(config.get("visibleUserIds", []))
        if config["visibilityMode"] == "custom"
        else []
    )
    config["hotQuestions"] = _normalize_hot_questions(config.get("hotQuestions"))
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
    config["modelConfig"] = _merge_model_configs(config.get("modelConfig"))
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


def _select_public_robot_config(config: dict[str, Any], robot_id: str | None = None) -> dict[str, Any]:
    normalized = _normalize_config(config)
    robots = normalized["robots"]
    target_id = str(robot_id or normalized["defaultRobotId"] or "").strip()
    target = next((robot for robot in robots if robot.get("id") == target_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="机器人不存在")
    if not target.get("enabled", True):
        raise HTTPException(status_code=403, detail="机器人已停用")
    return _merge_robot_config(target)


async def ensure_public_robot_enabled(robot_id: str | None = None) -> dict[str, Any]:
    try:
        db_config = await _load_db_config()
        if db_config:
            return _select_public_robot_config(db_config, robot_id)
    except HTTPException:
        raise
    except Exception:
        logger.warning("Database unavailable for robot enabled check, using file fallback")

    return _select_public_robot_config(_normalize_config(_load_file_config()), robot_id)


def _metric_robot_filter(robot_id: str, default_robot_id: str):
    if robot_id and robot_id == default_robot_id:
        return or_(
            ConsultationMetric.robot_id == robot_id,
            ConsultationMetric.robot_id == "",
            ConsultationMetric.robot_id.is_(None),
        )
    if robot_id:
        return ConsultationMetric.robot_id == robot_id
    return None


async def _current_default_robot_id() -> str:
    try:
        config = _normalize_config(await _load_db_config() or _load_file_config())
        return str(config.get("defaultRobotId") or "").strip()
    except Exception:
        logger.warning("Failed to resolve default robot id for hot questions")
        return ""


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


async def get_robot_model_config(robot_id: str | None = None, model_type: str = "text") -> dict[str, Any]:
    try:
        db_config = await _load_db_config()
        if db_config:
            robot = _select_robot_config(db_config, robot_id)
            return _select_model_config(robot.get("modelConfig"), model_type, include_settings_api_key=True)
    except Exception:
        logger.warning("Database unavailable for robot model config, using file fallback")

    robot = _select_robot_config(_normalize_config(_load_file_config()), robot_id)
    return _select_model_config(robot.get("modelConfig"), model_type, include_settings_api_key=True)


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
            return _public_robot_config(_select_public_robot_config(config, robot_id))
    except HTTPException:
        raise
    except Exception:
        logger.warning("Database unavailable for consult page config, using file fallback")

    return _public_robot_config(_select_public_robot_config(_normalize_config(_load_file_config()), robot_id))


@router.get("/hot-questions")
async def get_public_hot_questions(robot_id: str = "", limit: int = 48):
    robot_id = robot_id.strip()[:120]
    limit = max(1, min(int(limit or 48), 48))
    default_robot_id = await _current_default_robot_id()

    filters = [
        ConsultationMetric.source == "consult",
        ConsultationMetric.question != "",
        ConsultationMetric.question != "[图片]",
    ]
    robot_filter = _metric_robot_filter(robot_id, default_robot_id)
    if robot_filter is not None:
        filters.append(robot_filter)

    async with async_session() as session:
        stmt = (
            select(
                ConsultationMetric.question.label("question"),
                func.count(ConsultationMetric.id).label("count"),
                func.max(ConsultationMetric.created_at).label("last_asked_at"),
            )
            .where(*filters)
            .group_by(ConsultationMetric.question)
            .order_by(desc("count"), desc("last_asked_at"))
            .limit(limit)
        )
        rows = (await session.execute(stmt)).all()

    return [
        {
            "question": row.question,
            "count": int(row.count or 0),
            "last_asked_at": row.last_asked_at.isoformat() if row.last_asked_at else None,
        }
        for row in rows
    ]


@router.get("/robots-config")
async def get_robot_config_collection(user: dict = Depends(require_permission("robot:config"))):
    try:
        db_config = await _load_db_config()
        if db_config:
            config = _normalize_config(db_config)
            _save_file_config(config)
            return _visible_robot_collection(config, user)
    except Exception:
        logger.warning("Database unavailable for robot config, using file fallback")

    return _visible_robot_collection(_normalize_config(_load_file_config()), user)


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
        existing_config = await _load_db_config()
    except Exception:
        logger.warning("Database unavailable while loading robot config before save")
        existing_config = _load_file_config()
    if existing_config:
        config = _merge_hidden_robots_for_user(existing_config, config, user)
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
