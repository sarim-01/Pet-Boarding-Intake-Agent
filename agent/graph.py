"""The intake agent's state graph.

Flow: classify_intent -> route to one of {handle_override,
handle_unsupported_action, answer_faq, parse_intake}. A booking-intent
message continues to check_records -> (issues found? -> respond_with_issue,
ending the turn so the owner can reply; else -> generate_output).

classify_intent is a single LLM call replacing three separate
keyword-gated classifiers — see nodes.py for why.

The loop-back behavior happens across turns, not within one graph run: if
issues are found, the turn ends with a question. The owner's next message
re-enters at classify_intent, which merges new information into what's
already known, and check_records runs again with the update.
"""

from langgraph.graph import END, StateGraph

from agent.nodes import (
    answer_faq,
    check_records,
    classify_intent,
    generate_output,
    handle_override,
    handle_unsupported_action,
    parse_intake,
    respond_with_issue,
    route_after_check,
    route_intent,
)
from agent.state import AgentState


def build_graph(checkpointer=None):
    graph = StateGraph(AgentState)

    graph.add_node("classify_intent", classify_intent)
    graph.add_node("handle_override", handle_override)
    graph.add_node("handle_unsupported_action", handle_unsupported_action)
    graph.add_node("answer_faq", answer_faq)
    graph.add_node("parse_intake", parse_intake)
    graph.add_node("check_records", check_records)
    graph.add_node("respond_with_issue", respond_with_issue)
    graph.add_node("generate_output", generate_output)

    graph.set_entry_point("classify_intent")
    graph.add_conditional_edges(
        "classify_intent",
        route_intent,
        {
            "handle_override": "handle_override",
            "handle_unsupported_action": "handle_unsupported_action",
            "answer_faq": "answer_faq",
            "parse_intake": "parse_intake",
        },
    )
    graph.add_edge("handle_override", END)
    graph.add_edge("handle_unsupported_action", END)
    graph.add_edge("answer_faq", END)
    graph.add_edge("parse_intake", "check_records")
    graph.add_conditional_edges(
        "check_records",
        route_after_check,
        {
            "generate_output": "generate_output",
            "respond_with_issue": "respond_with_issue",
            "end_turn": END,
        },
    )
    graph.add_edge("respond_with_issue", END)
    graph.add_edge("generate_output", END)

    return graph.compile(checkpointer=checkpointer)