from sqlalchemy import desc, func, select, update

from app.models import Conversation, Message
from app.models.base import async_session
from app.schemas.chat import (
    ConversationListResponse,
    ConversationResponse,
    MessageCreate,
    MessageResponse,
)


async def _conv_to_response(conv: Conversation) -> ConversationResponse:
    return ConversationResponse(
        id=conv.id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[],
    )


async def _msg_to_response(msg: Message) -> MessageResponse:
    return MessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        thinking=msg.thinking,
        tool_calls=msg.tool_calls,
        created_at=msg.created_at,
    )


async def create_conversation(title: str = "New Chat") -> ConversationResponse:
    async with async_session() as session:
        conv = Conversation(title=title)
        session.add(conv)
        await session.commit()
        await session.refresh(conv)
        return await _conv_to_response(conv)


async def get_conversation(conv_id: int) -> ConversationResponse | None:
    async with async_session() as session:
        conv = await session.get(Conversation, conv_id)
        if conv is None:
            return None
        return await _conv_to_response(conv)


async def list_conversations(
    limit: int = 50, offset: int = 0
) -> ConversationListResponse:
    async with async_session() as session:
        total_result = await session.execute(
            select(func.count()).select_from(Conversation)
        )
        total = total_result.scalar()

        result = await session.execute(
            select(Conversation)
            .order_by(desc(Conversation.updated_at), desc(Conversation.id))
            .limit(limit)
            .offset(offset)
        )
        convs = result.scalars().all()
        return ConversationListResponse(
            conversations=[await _conv_to_response(c) for c in convs],
            total=total,
        )


async def add_message(data: MessageCreate) -> MessageResponse:
    async with async_session() as session:
        msg = Message(
            conversation_id=data.conversation_id,
            role=data.role,
            content=data.content,
            thinking=data.thinking,
            tool_calls=data.tool_calls,
        )
        session.add(msg)
        await session.flush()

        await session.execute(
            update(Conversation)
            .where(Conversation.id == data.conversation_id)
            .values(updated_at=func.now())
        )
        await session.commit()
        await session.refresh(msg)
        return await _msg_to_response(msg)


async def get_messages(conv_id: int) -> list[MessageResponse]:
    async with async_session() as session:
        result = await session.execute(
            select(Message)
            .where(Message.conversation_id == conv_id)
            .order_by(Message.created_at, Message.id)
        )
        msgs = result.scalars().all()
        return [await _msg_to_response(m) for m in msgs]


async def delete_conversation(conv_id: int) -> bool:
    async with async_session() as session:
        conv = await session.get(Conversation, conv_id)
        if conv is None:
            return False
        await session.delete(conv)
        await session.commit()
        return True


async def update_conversation_title(
    conv_id: int, title: str
) -> ConversationResponse | None:
    async with async_session() as session:
        conv = await session.get(Conversation, conv_id)
        if conv is None:
            return None
        conv.title = title
        await session.commit()
        await session.refresh(conv)
        return await _conv_to_response(conv)