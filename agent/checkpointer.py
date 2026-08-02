"""Postgres-backed checkpointer for multi-turn conversation state.

Without this, every graph.invoke() call starts from blank state — the
loop-back behavior (owner replies, agent re-checks with merged info)
cannot work across separate messages without it.
"""

import os
from contextlib import contextmanager

from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]


@contextmanager
def get_checkpointer():
    with PostgresSaver.from_conn_string(DATABASE_URL) as checkpointer:
        checkpointer.setup()
        yield checkpointer