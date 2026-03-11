import time
from langchain_core.messages import HumanMessage

from src.graph.state import OrchestratorState
from src.llm.provider import get_llm_provider
from src.llm.prompts import INTENT_CLASSIFICATION_SYSTEM, INTENT_CLASSIFICATION_USER
from src.config.constants import IntentType


KEYWORD_INTENT_MAP = {
    IntentType.CONVERSATIONAL: [
        "hello", "hi", "hey", "thanks", "thank you", "bye", "goodbye",
        "what can you do", "who are you", "help",
    ],
    IntentType.CLARIFICATION: [
        "tell me more", "elaborate", "what do you mean", "explain more",
        "can you clarify", "more details",
    ],
}


def _keyword_fallback(query: str) -> tuple[str, float] | None:
    query_lower = query.lower().strip()
    for intent, keywords in KEYWORD_INTENT_MAP.items():
        for keyword in keywords:
            if keyword in query_lower:
                return intent, 0.85
    return None


async def classify_intent(state: OrchestratorState) -> dict:
    start = time.monotonic()
    query = state["query"]
    messages = state.get("messages", [])

    history_text = ""
    if messages:
        recent = messages[-6:]
        history_lines = []
        for msg in recent:
            role = "User" if isinstance(msg, HumanMessage) else "Assistant"
            history_lines.append(f"{role}: {msg.content[:200]}")
        history_text = "\n".join(history_lines)

    llm = get_llm_provider()

    try:
        result = await llm.generate_structured(
            messages=[
                {"role": "system", "content": INTENT_CLASSIFICATION_SYSTEM},
                {
                    "role": "user",
                    "content": INTENT_CLASSIFICATION_USER.format(
                        conversation_history=history_text or "No prior conversation",
                        query=query,
                    ),
                },
            ],
            temperature=0.0,
        )

        intent = result.get("intent", IntentType.TECHNICAL_SEARCH)
        confidence = result.get("confidence", 0.5)
        reasoning = result.get("reasoning", "")

        valid_intents = {i.value for i in IntentType}
        if intent not in valid_intents:
            intent = IntentType.TECHNICAL_SEARCH
            confidence = 0.4

    except Exception:
        fallback = _keyword_fallback(query)
        if fallback:
            intent, confidence = fallback
            reasoning = "Classified via keyword fallback due to LLM failure"
        else:
            intent = IntentType.TECHNICAL_SEARCH
            confidence = 0.3
            reasoning = "Default classification due to LLM failure"

    latency = int((time.monotonic() - start) * 1000)

    return {
        "intent": intent,
        "intent_confidence": confidence,
        "intent_reasoning": reasoning,
        "node_execution_path": ["intent_classifier"],
        "metadata": {
            **state.get("metadata", {}),
            "intent_classification_ms": latency,
        },
    }
