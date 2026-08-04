"""Quick manual check: run `python manual_test.py` and read the output.
Not a pytest file — just a fast way to see the agent respond once before
writing the real integration test suite.
"""

from langchain_core.messages import HumanMessage

from agent.graph import build_graph

graph = build_graph()

result = graph.invoke(
    {
        "messages": [
            HumanMessage(
                content="Hi, I need to board my dog Bella for Sarah Lee, June 1 2026 to June 10 2026."
            )
        ],
        "parsed_intake": None,
        "pet_id": None,
        "species": None,
        "size_category": None,
        "run_type": None,
        "issues": None,
        "intent": None,
        "override_reason": None,
        "is_new_profile": None,
        "confirmed_booking_id": None,
    }
)

for message in result["messages"]:
    print(f"{message.type}: {message.content}")