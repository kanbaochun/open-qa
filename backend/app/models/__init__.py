from app.models.annotation import Annotation, AnnotationTask
from app.models.account import (
    SysMenu,
    SysOperationLog,
    SysRole,
    SysRoleDataScope,
    SysRoleMenu,
    SysUser,
    SysUserRole,
)
from app.models.base import Base
from app.models.chat import ConsultationMetric, Conversation, Message
from app.models.hindsight_memory import HindsightMemoryOutbox
from app.models.consult_page import ConsultPageConfig
from app.models.knowledge import Document, DocumentChunk, KnowledgeBase, KnowledgeFaq, KnowledgeFaqChunk
from app.models.quality import MessageQualityFeedback
from app.models.service_record import ServiceRecord
from app.models.skill import Skill
from app.models.sensitive_word import SensitiveWordSet

__all__ = [
    "Base",
    "Annotation",
    "AnnotationTask",
    "SysMenu",
    "SysOperationLog",
    "SysRole",
    "SysRoleDataScope",
    "SysRoleMenu",
    "SysUser",
    "SysUserRole",
    "Conversation",
    "Message",
    "ConsultationMetric",
    "HindsightMemoryOutbox",
    "ConsultPageConfig",
    "Document",
    "DocumentChunk",
    "KnowledgeBase",
    "KnowledgeFaq",
    "KnowledgeFaqChunk",
    "MessageQualityFeedback",
    "Skill",
    "SensitiveWordSet",
    "ServiceRecord",
]
