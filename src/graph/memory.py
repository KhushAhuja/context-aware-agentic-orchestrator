import uuid

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Message, Conversation
from src.config.settings import get_settings
from src.config.constants import MessageRole
from src.llm.provider import get_llm_provider
from src.llm.prompts import CONVERSATION_SUMMARY_SYSTEM, CONVERSATION_SUMMARY_USER


class ConversationMemory:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._settings = get_settings().orchestrator

    async def get_or_create_conversation(
        self, conversation_id: str | None = None
    ) -> uuid.UUID:
        if conversation_id:
            conv_uuid = uuid.UUID(conversation_id)
            result = await self._session.execute(
                select(Conversation).where(Conversation.id == conv_uuid)
            )
            existing = result.scalar_one_or_none()
            if existing:
                return existing.id

        conversation = Conversation(
            title="New Conversation",
            message_count=0,
        )
        self._session.add(conversation)
        await self._session.flush()
        return conversation.id

    async def load_history(self, conversation_id: uuid.UUID) -> list[BaseMessage]:
        max_messages = self._settings.max_conversation_history

        result = await self._session.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sequence_number.desc())
            .limit(max_messages)
        )
        db_messages = list(reversed(result.scalars().all()))

        if len(db_messages) >= self._settings.conversation_summary_threshold:
            return await self._load_with_summary(conversation_id, db_messages)

        langchain_messages: list[BaseMessage] = []
        for msg in db_messages:
            if msg.role == MessageRole.USER:
                langchain_messages.append(HumanMessage(content=msg.content))
            elif msg.role == MessageRole.ASSISTANT:
                langchain_messages.append(AIMessage(content=msg.content))
            elif msg.role == MessageRole.SYSTEM:
                langchain_messages.append(SystemMessage(content=msg.content))

        return langchain_messages

    async def _load_with_summary(
        self,
        conversation_id: uuid.UUID,
        all_messages: list[Message],
    ) -> list[BaseMessage]:
        conversation = await self._session.get(Conversation, conversation_id)

        if conversation and conversation.summary:
            summary_msg = SystemMessage(
                content=f"Previous conversation summary: {conversation.summary}"
            )
            recent_count = min(6, len(all_messages))
            recent = all_messages[-recent_count:]

            result: list[BaseMessage] = [summary_msg]
            for msg in recent:
                if msg.role == MessageRole.USER:
                    result.append(HumanMessage(content=msg.content))
                elif msg.role == MessageRole.ASSISTANT:
                    result.append(AIMessage(content=msg.content))
            return result

        summary = await self._generate_summary(all_messages[:-6])

        if conversation:
            conversation.summary = summary
            await self._session.flush()

        summary_msg = SystemMessage(content=f"Previous conversation summary: {summary}")
        recent = all_messages[-6:]

        result = [summary_msg]
        for msg in recent:
            if msg.role == MessageRole.USER:
                result.append(HumanMessage(content=msg.content))
            elif msg.role == MessageRole.ASSISTANT:
                result.append(AIMessage(content=msg.content))
        return result

    async def _generate_summary(self, messages: list[Message]) -> str:
        llm = get_llm_provider()
        messages_text = ""
        for msg in messages:
            messages_text += f"{msg.role}: {msg.content[:300]}\n"

        response = await llm.generate(
            messages=[
                {"role": "system", "content": CONVERSATION_SUMMARY_SYSTEM},
                {
                    "role": "user",
                    "content": CONVERSATION_SUMMARY_USER.format(messages=messages_text),
                },
            ],
            temperature=0.3,
            max_tokens=500,
        )
        return response.content

    async def save_message(
        self,
        conversation_id: uuid.UUID,
        role: str,
        content: str,
        intent: str | None = None,
        hallucination_score: float | None = None,
        latency_ms: int | None = None,
        metadata: dict | None = None,
    ) -> Message:
        count_result = await self._session.execute(
            select(func.count(Message.id)).where(
                Message.conversation_id == conversation_id
            )
        )
        current_count = count_result.scalar() or 0

        message = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            sequence_number=current_count + 1,
            intent=intent,
            hallucination_score=hallucination_score,
            latency_ms=latency_ms,
            metadata_=metadata or {},
        )
        self._session.add(message)

        conversation = await self._session.get(Conversation, conversation_id)
        if conversation:
            conversation.message_count = current_count + 1

        await self._session.flush()
        return message

    async def get_conversation_messages(
        self, conversation_id: uuid.UUID
    ) -> list[Message]:
        result = await self._session.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sequence_number)
        )
        return list(result.scalars().all())
