"""FastAPI wrapper around the pet boarding intake agent.

The Postgres checkpointer connection is opened once at server startup and
kept open for the server's lifetime (FastAPI's lifespan pattern), rather
than per-request — matches how the tests use it, just scoped to the whole
process instead of one test function.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from agent.checkpointer import get_checkpointer
from agent.graph import build_graph

app_state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    with get_checkpointer() as checkpointer:
        app_state["graph"] = build_graph(checkpointer=checkpointer)
        yield
    app_state.clear()


app = FastAPI(title="Pet Boarding Intake Agent", lifespan=lifespan)

# Permissive for local development and the demo. A production
# deployment should restrict this to the actual frontend's domain.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    thread_id: str
    message: str


class ChatResponse(BaseModel):
    reply: str
    status: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    graph = app_state["graph"]
    config = {"configurable": {"thread_id": request.thread_id}}

    # A brand-new thread has no checkpointed state yet and needs every
    # field initialized. A continuing thread must NOT resend those fields
    # — LangGraph's default per-channel merge is last-write-wins, so
    # resending parsed_intake=None on turn 2 would silently erase
    # everything learned in turn 1.
    existing_state = graph.get_state(config)
    is_new_thread = not existing_state.values

    if is_new_thread:
        input_state = {
            "messages": [HumanMessage(content=request.message)],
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
    else:
        input_state = {"messages": [HumanMessage(content=request.message)]}

    try:
        result = graph.invoke(input_state, config=config)
    except Exception as e:
        # Surface a clean, readable error (e.g. an upstream LLM rate limit)
        # instead of an unhandled crash — callers can detect "rate" or
        # "quota" in this message and back off rather than treating it as
        # a hard failure.
        raise HTTPException(status_code=503, detail=f"Agent request failed: {e}")

    return ChatResponse(reply=result["messages"][-1].content, status="ok")