import time

from langchain_core.messages import HumanMessage, AIMessage

from src.graph.state import OrchestratorState
from src.llm.provider import get_llm_provider
from src.llm.prompts import (
    CONVERSATIONAL_SYSTEM,
    CONVERSATIONAL_USER,
    CLARIFICATION_SYSTEM,
    CLARIFICATION_USER,
)


async def handle_conversational(state: OrchestratorState) -> dict:
    start = time.monotonic()
    query = state["query"]
    messages = state.get("messages", [])

    history_text = ""
    if messages:
        recent = messages[-6:]
        lines = []
        for msg in recent:
            role = "User" if isinstance(msg, HumanMessage) else "Assistant"
            lines.append(f"{role}: {msg.content[:200]}")
        history_text = "\n".join(lines)

    llm = get_llm_provider()
    response = await llm.generate(
        messages=[
            {"role": "system", "content": CONVERSATIONAL_SYSTEM},
            {
                "role": "user",
                "content": CONVERSATIONAL_USER.format(
                    conversation_history=history_text or "No prior conversation",
                    query=query,
                ),
            },
        ],
        temperature=0.7,
    )

    latency = int((time.monotonic() - start) * 1000)

    return {
        "final_response": response.content,
        "generated_response": response.content,
        "node_execution_path": state.get("node_execution_path", []) + ["conversational"],
        "messages": [AIMessage(content=response.content)],
        "metadata": {
            **state.get("metadata", {}),
            "conversational_ms": latency,
        },
    }


async def handle_clarification(state: OrchestratorState) -> dict:
    start = time.monotonic()
    query = state["query"]
    messages = state.get("messages", [])

    history_text = ""
    if messages:
        recent = messages[-4:]
        lines = []
        for msg in recent:
            role = "User" if isinstance(msg, HumanMessage) else "Assistant"
            lines.append(f"{role}: {msg.content[:200]}")
        history_text = "\n".join(lines)

    llm = get_llm_provider()
    response = await llm.generate(
        messages=[
            {"role": "system", "content": CLARIFICATION_SYSTEM},
            {
                "role": "user",
                "content": CLARIFICATION_USER.format(
                    conversation_history=history_text or "No prior conversation",
                    query=query,
                ),
            },
        ],
        temperature=0.3,
    )

    latency = int((time.monotonic() - start) * 1000)

    return {
        "final_response": response.content,
        "generated_response": response.content,
        "node_execution_path": state.get("node_execution_path", []) + ["clarification"],
        "messages": [AIMessage(content=response.content)],
        "metadata": {
            **state.get("metadata", {}),
            "clarification_ms": latency,
        },
    }
