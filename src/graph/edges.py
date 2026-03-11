from src.graph.state import OrchestratorState
from src.config.constants import IntentType
from src.config.settings import get_settings


def route_by_intent(state: OrchestratorState) -> str:
    intent = state.get("intent", IntentType.TECHNICAL_SEARCH)

    routing_table = {
        IntentType.TECHNICAL_SEARCH: "retrieval",
        IntentType.CONVERSATIONAL: "conversational",
        IntentType.CLARIFICATION: "clarification",
        IntentType.OFF_TOPIC: "conversational",
    }

    return routing_table.get(intent, "retrieval")


def check_groundedness(state: OrchestratorState) -> str:
    is_grounded = state.get("is_grounded", True)
    retry_count = state.get("hallucination_retry_count", 0)
    settings = get_settings()
    max_retries = settings.orchestrator.max_hallucination_retries

    if is_grounded:
        return "grounded"

    if retry_count >= max_retries:
        return "max_retries_exceeded"

    return "needs_regeneration"


def should_check_hallucination(state: OrchestratorState) -> str:
    generated = state.get("generated_response", "")
    reranked = state.get("reranked_results", [])

    if not generated:
        return "skip_check"

    if not reranked:
        return "skip_check"

    return "run_check"
