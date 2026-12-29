"""Durable checkpointer and long-term store: Postgres when DATABASE_URL points there, SQLite files otherwise."""
import os
from contextlib import asynccontextmanager


def _pg() -> str | None:
    url = os.environ.get("DATABASE_URL", "")
    return url.replace("postgresql+psycopg://", "postgresql://") if url.startswith("postgres") else None


@asynccontextmanager
async def open_memory():
    """Yields (checkpointer, store)."""
    if _pg():
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from langgraph.store.postgres.aio import AsyncPostgresStore

        async with AsyncPostgresSaver.from_conn_string(_pg()) as cp, AsyncPostgresStore.from_conn_string(_pg()) as st:
            await cp.setup()
            await st.setup()
            yield cp, st
        return
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
    from langgraph.store.sqlite.aio import AsyncSqliteStore

    base = os.environ.get("GIGBID_VAR", "var")
    os.makedirs(base, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(f"{base}/checkpoints.db") as cp, AsyncSqliteStore.from_conn_string(f"{base}/memory.db") as st:
        await cp.setup()
        await st.setup()
        yield cp, st
