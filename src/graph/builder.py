from langgraph.graph import StateGraph, START, END

from src.graph.state import OrchestratorState
from src.graph.nodes.intent_classifier import classify_intent
from src.graph.nodes.retrieval import retrieve_context
from src.graph.nodes.hallucination_guard import check_hallucination
from src.graph.nodes.response_synthesizer import synthesize_response
from src.graph.nodes.conversational import handle_conversational, handle_clarification
from src.graph.edges import route_by_intent, check_groundedness


def build_orchestrator_graph() -> StateGraph:
    graph = StateGraph(OrchestratorState)

    graph.add_node("intent_classifier", classify_intent)
    graph.add_node("retrieval", retrieve_context)
    graph.add_node("response_synthesizer", synthesize_response)
    graph.add_node("hallucination_guard", check_hallucination)
    graph.add_node("conversational", handle_conversational)
    graph.add_node("clarification", handle_clarification)

    graph.add_edge(START, "intent_classifier")

    graph.add_conditional_edges(
        "intent_classifier",
        route_by_intent,
        {
            "retrieval": "retrieval",
            "conversational": "conversational",
            "clarification": "clarification",
        },
    )

    graph.add_edge("retrieval", "response_synthesizer")

    graph.add_edge("response_synthesizer", "hallucination_guard")

    graph.add_conditional_edges(
        "hallucination_guard",
        check_groundedness,
        {
            "grounded": END,
            "needs_regeneration": "response_synthesizer",
            "max_retries_exceeded": END,
        },
    )

    graph.add_edge("conversational", END)
    graph.add_edge("clarification", END)

    return graph


_compiled_graph = None


def get_compiled_graph():
    global _compiled_graph
    if _compiled_graph is None:
        graph = build_orchestrator_graph()
        _compiled_graph = graph.compile()
    return _compiled_graph
