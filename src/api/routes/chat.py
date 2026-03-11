import time
import uuid

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from langchain_core.messages import HumanMessage
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db
from src.api.schemas import ChatRequest, ChatResponse, CitationResponse
from src.graph.builder import get_compiled_graph
from src.graph.memory import ConversationMemory
from src.config.constants import MessageRole

router = APIRouter(prefix="/api/v1", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
):
    start_time = time.monotonic()

    memory = ConversationMemory(db)
    conversation_id = await memory.get_or_create_conversation(request.conversation_id)

    await memory.save_message(
        conversation_id=conversation_id,
        role=MessageRole.USER,
        content=request.query,
    )

    history = await memory.load_history(conversation_id)

    initial_state = {
        "query": request.query,
        "conversation_id": str(conversation_id),
        "intent": "",
        "intent_confidence": 0.0,
        "intent_reasoning": "",
        "retrieval_results": [],
        "reranked_results": [],
        "generated_response": "",
        "hallucination_score": 0.0,
        "hallucination_details": {},
        "is_grounded": True,
        "hallucination_retry_count": 0,
        "citations": [],
        "final_response": "",
        "messages": history + [HumanMessage(content=request.query)],
        "node_execution_path": [],
        "error": None,
        "metadata": {},
    }

    graph = get_compiled_graph()
    result = await graph.ainvoke(initial_state)

    total_latency = int((time.monotonic() - start_time) * 1000)

    final_response = result.get("final_response", "I encountered an error processing your request.")

    await memory.save_message(
        conversation_id=conversation_id,
        role=MessageRole.ASSISTANT,
        content=final_response,
        intent=result.get("intent"),
        hallucination_score=result.get("hallucination_score"),
        latency_ms=total_latency,
        metadata=result.get("metadata", {}),
    )

    citations = []
    for c in result.get("citations", []):
        citations.append(CitationResponse(
            source_index=c.source_index,
            content_snippet=c.content_snippet,
            relevance_score=c.relevance_score,
            document_id=c.document_id,
        ))

    return ChatResponse(
        response=final_response,
        conversation_id=str(conversation_id),
        intent=result.get("intent", "unknown"),
        intent_confidence=result.get("intent_confidence", 0.0),
        hallucination_score=result.get("hallucination_score"),
        is_grounded=result.get("is_grounded", True),
        citations=citations,
        node_path=result.get("node_execution_path", []),
        latency_ms=total_latency,
        metadata=result.get("metadata", {}),
    )


@router.websocket("/chat/stream")
async def chat_stream(websocket: WebSocket):
    await websocket.accept()

    try:
        while True:
            data = await websocket.receive_json()
            query = data.get("query", "")
            conversation_id = data.get("conversation_id")

            if not query:
                await websocket.send_json({"error": "query is required"})
                continue

            await websocket.send_json({
                "type": "status",
                "node": "intent_classifier",
                "message": "Classifying query intent...",
            })

            from src.db.engine import get_db_session
            async with get_db_session() as session:
                memory = ConversationMemory(session)
                conv_id = await memory.get_or_create_conversation(conversation_id)

                await memory.save_message(
                    conversation_id=conv_id,
                    role=MessageRole.USER,
                    content=query,
                )

                history = await memory.load_history(conv_id)

                initial_state = {
                    "query": query,
                    "conversation_id": str(conv_id),
                    "intent": "",
                    "intent_confidence": 0.0,
                    "intent_reasoning": "",
                    "retrieval_results": [],
                    "reranked_results": [],
                    "generated_response": "",
                    "hallucination_score": 0.0,
                    "hallucination_details": {},
                    "is_grounded": True,
                    "hallucination_retry_count": 0,
                    "citations": [],
                    "final_response": "",
                    "messages": history + [HumanMessage(content=query)],
                    "node_execution_path": [],
                    "error": None,
                    "metadata": {},
                }

                graph = get_compiled_graph()

                async for event in graph.astream(initial_state):
                    for node_name, node_output in event.items():
                        await websocket.send_json({
                            "type": "node_update",
                            "node": node_name,
                            "data": {
                                "intent": node_output.get("intent"),
                                "is_grounded": node_output.get("is_grounded"),
                                "hallucination_score": node_output.get("hallucination_score"),
                            },
                        })

                        if "final_response" in node_output and node_output["final_response"]:
                            await websocket.send_json({
                                "type": "response",
                                "content": node_output["final_response"],
                                "conversation_id": str(conv_id),
                            })

                            await memory.save_message(
                                conversation_id=conv_id,
                                role=MessageRole.ASSISTANT,
                                content=node_output["final_response"],
                                intent=node_output.get("intent"),
                            )

    except WebSocketDisconnect:
        pass
    except Exception as e:
        await websocket.send_json({"type": "error", "message": str(e)})
        await websocket.close()
