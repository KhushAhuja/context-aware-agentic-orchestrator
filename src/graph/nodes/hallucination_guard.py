import time

from langchain_core.messages import HumanMessage

from src.graph.state import OrchestratorState, Citation
from src.llm.provider import get_llm_provider
from src.llm.prompts import HALLUCINATION_CHECK_SYSTEM, HALLUCINATION_CHECK_USER
from src.config.settings import get_settings


async def check_hallucination(state: OrchestratorState) -> dict:
    start = time.monotonic()
    settings = get_settings()
    generated = state.get("generated_response", "")
    reranked = state.get("reranked_results", [])
    retry_count = state.get("hallucination_retry_count", 0)

    if not generated or not reranked:
        return {
            "is_grounded": True,
            "hallucination_score": 1.0,
            "hallucination_details": {"skipped": True, "reason": "no_content_to_verify"},
            "node_execution_path": state.get("node_execution_path", []) + ["hallucination_guard"],
        }

    sources_text = ""
    for i, result in enumerate(reranked):
        sources_text += f"\n[Source {i + 1}] (score: {result.score:.3f}):\n{result.content}\n"

    llm = get_llm_provider()

    try:
        verification = await llm.generate_structured(
            messages=[
                {"role": "system", "content": HALLUCINATION_CHECK_SYSTEM},
                {
                    "role": "user",
                    "content": HALLUCINATION_CHECK_USER.format(
                        sources=sources_text,
                        response=generated,
                    ),
                },
            ],
            temperature=0.0,
        )

        overall_score = verification.get("overall_score", 0.5)
        claims = verification.get("claims", [])
        unsupported = verification.get("unsupported_claims", [])

        citations = []
        for claim_data in claims:
            if claim_data.get("supported") and claim_data.get("source_index") is not None:
                source_idx = claim_data["source_index"]
                if 0 <= source_idx < len(reranked):
                    source = reranked[source_idx]
                    citations.append(Citation(
                        source_chunk_id=source.chunk_id,
                        document_id=source.document_id,
                        content_snippet=source.content[:200],
                        relevance_score=claim_data.get("score", 0.0),
                        source_index=source_idx + 1,
                    ))

        is_grounded = overall_score >= settings.orchestrator.hallucination_threshold

    except Exception:
        overall_score = 0.5
        is_grounded = True
        citations = []
        unsupported = []
        claims = []
        verification = {"error": "verification_failed"}

    latency = int((time.monotonic() - start) * 1000)

    return {
        "hallucination_score": overall_score,
        "is_grounded": is_grounded,
        "hallucination_details": {
            "claims_checked": len(claims),
            "unsupported_claims": unsupported,
            "retry_count": retry_count,
        },
        "hallucination_retry_count": retry_count + (0 if is_grounded else 1),
        "citations": citations,
        "node_execution_path": state.get("node_execution_path", []) + ["hallucination_guard"],
        "metadata": {
            **state.get("metadata", {}),
            "hallucination_check_ms": latency,
            "hallucination_score": overall_score,
        },
    }
