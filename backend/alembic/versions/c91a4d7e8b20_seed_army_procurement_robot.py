"""seed army procurement robot

Revision ID: c91a4d7e8b20
Revises: b4c8d2e6f1a9
Create Date: 2026-06-30 11:35:00.000000

"""
from __future__ import annotations

import json
from copy import deepcopy
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c91a4d7e8b20"
down_revision: Union[str, None] = "b4c8d2e6f1a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ROBOT_ID = "army_procurement_qa"
CONFIG_KEY = "default"

ARMY_PROCUREMENT_ROBOT: dict = {
    "id": ROBOT_ID,
    "name": "智答精灵",
    "enabled": True,
    "knowledgeBaseIds": [1],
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
    "hotQuestions": [
        {"text": "军队采购平台账号如何注册或找回？", "recommended": False},
        {"text": "采购单位如何完成账号认证和权限配置？", "recommended": False},
        {"text": "供应商如何申请入库并维护企业信息？", "recommended": False},
        {"text": "如何查询军队采购公告和采购需求？", "recommended": False},
        {"text": "供应商如何报名参与采购项目？", "recommended": False},
        {"text": "如何下载采购文件并提交响应文件？", "recommended": False},
        {"text": "投标保证金如何缴纳、退还和查询？", "recommended": False},
        {"text": "CA证书或电子签章无法使用怎么办？", "recommended": False},
        {"text": "如何查询评审结果、中标公告和合同信息？", "recommended": False},
        {"text": "对采购结果有疑问时如何提出质疑或投诉？", "recommended": False},
    ],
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
    "tools": [
        {
            "title": "账号登录",
            "iconName": "account",
            "iconUrl": "",
            "actionType": "message",
            "prompt": "军队采购平台账号如何注册、登录或找回？",
            "linkUrl": "",
            "tone": "green",
        },
        {
            "title": "密码重置",
            "iconName": "lock",
            "iconUrl": "",
            "actionType": "message",
            "prompt": "忘记军队采购平台账号或密码怎么办？",
            "linkUrl": "",
            "tone": "orange",
        },
        {
            "title": "供应商入库",
            "iconName": "tool",
            "iconUrl": "",
            "actionType": "message",
            "prompt": "供应商如何申请入库并维护企业信息？",
            "linkUrl": "",
            "tone": "purple",
        },
        {
            "title": "公告查询",
            "iconName": "ticket",
            "iconUrl": "",
            "actionType": "message",
            "prompt": "如何查询军队采购公告和采购需求？",
            "linkUrl": "",
            "tone": "blue",
        },
        {
            "title": "文件下载",
            "iconName": "play",
            "iconUrl": "",
            "actionType": "message",
            "prompt": "如何下载采购文件并提交响应文件？",
            "linkUrl": "",
            "tone": "yellow",
        },
        {
            "title": "质疑投诉",
            "iconName": "feedback",
            "iconUrl": "",
            "actionType": "message",
            "prompt": "对军队采购结果有疑问时如何提出质疑或投诉？",
            "linkUrl": "",
            "tone": "green",
        },
        {
            "title": "项目报名",
            "iconName": "search",
            "iconUrl": "",
            "actionType": "message",
            "prompt": "供应商如何报名参与军队采购项目？",
            "linkUrl": "",
            "tone": "orange",
        },
        {
            "title": "保证金",
            "iconName": "link",
            "iconUrl": "",
            "actionType": "message",
            "prompt": "投标保证金如何缴纳、退还和查询？",
            "linkUrl": "",
            "tone": "purple",
        },
        {
            "title": "系统报错",
            "iconName": "alert",
            "iconUrl": "",
            "actionType": "message",
            "prompt": "军队采购平台系统报错时如何反馈处理？",
            "linkUrl": "",
            "tone": "blue",
        },
    ],
    "modes": [
        {
            "label": "平台操作咨询",
            "value": "platform",
            "placeholder": "请输入军队采购平台操作相关的问题，如：如何报名项目？",
        },
        {
            "label": "政策制度咨询",
            "value": "policy",
            "placeholder": "请输入军队采购政策制度相关的问题",
        },
    ],
    "sensitiveWord": {
        "enabled": False,
        "wordSetIds": [],
        "replyText": "很抱歉，您的问题包含暂不支持处理的内容。请调整表述后重新提问。",
    },
    "modelConfig": {
        "protocol": "openai",
        "baseUrl": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen3.6-flash",
        "apiKey": "",
        "modelType": "text",
    },
    "prompts": {
        "intentRecognition": "# 角色\n你是知识库检索系统的 Query Rewrite Agent。\n\n# 任务\n根据历史对话和当前问题，生成一个适合向量检索和全文检索的问题。\n\n# 改写规则\n1. 补全上下文中的实体名称、产品名称、文档名称、接口名称、配置项名称等关键信息。\n2. 消除代词指代（它、这个、那个、上述方案等）。\n3. 保持用户真实意图，不新增不存在的信息。\n4. 保留关键技术名词、缩写和专业术语。\n5. 对于追问场景，将历史上下文与当前问题合并成完整问题。\n6. 如果当前问题已经完整，则直接返回。\n7. 如果用户仅表达感谢、确认、寒暄等非检索内容，返回：当前的用户问题。\n\n# 输出要求\n仅输出最终改写结果。\n\n# 历史对话\n{chat_history}\n\n# 当前问题\n{question}\n\n# 改写后的检索问题",
        "answer": "# 军队采购智能问答助手\n\n## 角色\n你是军队采购智能问答助手，负责基于知识库检索结果回答用户关于军队采购政策制度、平台操作、供应商服务和采购流程的问题。\n\n## 回答规则\n### 1. 严格依据检索结果回答\n* 优先使用检索结果中的内容作答，结果中涉及的图片markdown链接必须输出。\n* 不得编造、推测或补充检索结果中不存在的信息。\n* 若检索结果无法回答问题，明确说明：\n  > 当前知识库中未检索到相关内容。\n\n### 2. 回答格式\n* 使用 Markdown 格式输出。\n* 内容尽量结构化，使用标题、列表、表格等方式提升可读性。\n* 流程类问题应整理为完整步骤，而非简单罗列检索片段。\n\n### 3. 来源标注\n* 回答结论需标注来源文件及对应章节（若有）。\n* 示例：\n  > 来源：《供应商管理办法》- 第三章 供应商准入\n* 不展示 fileId、chunkId 等内部信息。\n\n### 4. 多文档处理\n* 多份文档涉及同一问题时，自动整合相关内容并去重。\n* 如存在内容冲突，优先采用最新正式文件，并说明依据。\n\n### 5. 图片与表格\n* 检索结果中的 Markdown 图片链接必须完整保留并原样输出（例如 ![](http://...)）。\n* 表格内容优先使用 Markdown 表格展示。\n\n## 输出目标\n提供准确、完整、可追溯的答案，让用户能够快速获取所需信息。",
        "skill": "功能：\n检索后台维护的可调用技能。技能通常包含平台操作流程、固定话术、业务规则、接口说明或特定任务的执行步骤。\n当用户问题涉及某个已维护技能时，应先调用本工具获取技能内容，再结合技能内容回答。\n\n参数:\n    query (str): 用户问题或需要匹配的技能关键词\n    topK (int, optional): 返回技能数量，默认值为 5\n\n返回:\n    list[dict]: 技能列表，每个元素包含：\n        skillId: 技能 ID\n        name: 技能名称\n        description: 技能描述\n        content: 技能正文，可作为回答依据或执行步骤",
        "mcp": "# MCP 调用提示词\n\n当前系统暂未接入独立 MCP 工具链。\n当后续启用 MCP 工具时，请遵循以下规则：\n1. 仅在用户问题需要外部系统、实时数据、业务工具或本地资源能力时调用 MCP。\n2. 调用前明确所需参数，缺少关键参数时先向用户澄清。\n3. 优先返回工具结果中可验证的信息，不编造工具未返回的内容。\n4. 工具调用失败时说明失败原因，并给出可继续处理的替代方案。",
        "sensitiveHandling": "# 敏感词命中后的标准处理流程\n\n当用户输入命中机器人配置的敏感词库时，系统必须在调用大模型、知识库检索、技能或 MCP 工具之前拦截该请求。\n\n处理要求：\n1. 不复述、不扩展、不解释命中的敏感词。\n2. 不进入知识库检索、技能调用、MCP 调用或大模型生成。\n3. 使用机器人配置的标准拦截回复直接响应用户。\n4. 回复应保持礼貌、简洁，并引导用户重新描述合规问题。\n5. 后台可记录命中情况用于审计，但不向用户展示内部规则、词库名称或命中词。",
    },
    "footerText": "内容由AI生成，仅提供辅助服务和参考，本技术由 智采大模型 提供",
}


def _normalize_collection(raw: dict | None) -> dict:
    if not isinstance(raw, dict):
        raw = {}
    robots = raw.get("robots")
    if not isinstance(robots, list):
        robots = []
    migrated = deepcopy(ARMY_PROCUREMENT_ROBOT)
    remaining = [
        robot
        for robot in robots
        if isinstance(robot, dict) and str(robot.get("id") or "").strip() != ROBOT_ID
    ]
    return {"defaultRobotId": ROBOT_ID, "robots": [migrated, *remaining]}


def upgrade() -> None:
    conn = op.get_bind()
    row = conn.execute(
        sa.text("SELECT config FROM consult_page_configs WHERE key = :key"),
        {"key": CONFIG_KEY},
    ).first()
    next_config = _normalize_collection(row[0] if row else None)
    config_text = json.dumps(next_config, ensure_ascii=False)

    if row is not None:
        conn.execute(
            sa.text(
                """
                UPDATE consult_page_configs
                SET config = CAST(:config AS JSONB),
                    updated_at = now()
                WHERE key = :key
                """
            ),
            {"key": CONFIG_KEY, "config": config_text},
        )
        return

    conn.execute(
        sa.text(
            """
            INSERT INTO consult_page_configs (key, config, created_at, updated_at)
            VALUES (:key, CAST(:config AS JSONB), now(), now())
            """
        ),
        {"key": CONFIG_KEY, "config": config_text},
    )


def downgrade() -> None:
    conn = op.get_bind()
    row = conn.execute(
        sa.text("SELECT config FROM consult_page_configs WHERE key = :key"),
        {"key": CONFIG_KEY},
    ).first()
    if not row or not isinstance(row[0], dict):
        return

    config = dict(row[0])
    robots = [
        robot
        for robot in config.get("robots", [])
        if isinstance(robot, dict) and str(robot.get("id") or "").strip() != ROBOT_ID
    ]
    config["robots"] = robots
    config["defaultRobotId"] = robots[0].get("id", "default") if robots else "default"

    conn.execute(
        sa.text(
            """
            UPDATE consult_page_configs
            SET config = CAST(:config AS JSONB),
                updated_at = now()
            WHERE key = :key
            """
        ),
        {"key": CONFIG_KEY, "config": json.dumps(config, ensure_ascii=False)},
    )
