import time

from langchain_core.messages import HumanMessage, AIMessage

from src.graph.state import OrchestratorState
from src.llm.provider import get_llm_provider
from src.llm.prompts import RAG_SYSTEM, RAG_USER, RESPONSE_WITH_CITATIONS


async def synthesize_response(state: OrchestratorState) -> dict:
    start = time.monotonic()
    query = state["query"]
    reranked = state.get("reranked_results", [])
    messages = state.get("messages", [])
    is_grounded = state.get("is_grounded", True)
    citations = state.get("citations", [])
    hallucination_details = state.get("hallucination_details", {})

    history_text = ""
    if messages:
        recent = messages[-6:]
        lines = []
        for msg in recent:
            role = "User" if isinstance(msg, HumanMessage) else "Assistant"
            lines.append(f"{role}: {msg.content[:300]}")
        history_text = "\n".join(lines)

    context_text = ""
    for i, result in enumerate(reranked):
        context_text += f"\n[Source {i + 1}]:\n{result.content}\n"

    llm = get_llm_provider()

    needs_regeneration = (
        not is_grounded
        and state.get("hallucination_retry_count", 0) > 0
        and state.get("generated_response", "")
    )

    if needs_regeneration:
        unsupported = hallucination_details.get("unsupported_claims", [])
        constraint_note = ""
        if unsupported:
            constraint_note = (
                "\n\nIMPORTANT: Your previous response contained unsupported claims: "
                + "; ".join(unsupported[:3])
                + "\nDo NOT include these claims. Only state what is directly supported by the sources."
            )

        response = await llm.generate(
            messages=[
                {"role": "system", "content": RAG_SYSTEM + constraint_note},
                {
                    "role": "user",
                    "content": RAG_USER.format(
                        context=context_text or "No relevant context found.",
                        conversation_history=history_text or "No prior conversation",
                        query=query,
                    ),
                },
            ],
        )
        generated = response.content
    elif not state.get("generated_response"):
        response = await llm.generate(
            messages=[
                {"role": "system", "content": RAG_SYSTEM},
                {
                    "role": "user",
                    "content": RAG_USER.format(
                        context=context_text or "No relevant context found.",
                        conversation_history=history_text or "No prior conversation",
                        query=query,
                    ),
                },
            ],
        )
        generated = response.content
    else:
        generated = state["generated_response"]

    if citations and is_grounded:
        final_response = generated
    else:
        final_response = generated

    latency = int((time.monotonic() - start) * 1000)

    return {
        "generated_response": generated,
        "final_response": final_response,
        "node_execution_path": state.get("node_execution_path", []) + ["response_synthesizer"],
        "messages": [AIMessage(content=final_response)],
        "metadata": {
            **state.get("metadata", {}),
            "synthesis_ms": latency,
        },
    }
