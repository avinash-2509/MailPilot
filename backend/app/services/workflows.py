from contextlib import asynccontextmanager
from functools import lru_cache

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command

from ..agents.graph import build_graph
from ..config import get_settings


class WorkflowRuntime:
    def __init__(self):
        self._context = None
        self.checkpointer = None
        self.graph = None

    async def start(self) -> None:
        settings = get_settings()
        if settings.app_env == "test":
            self.checkpointer = InMemorySaver()
        else:
            self._context = AsyncPostgresSaver.from_conn_string(settings.checkpoint_database_url)
            self.checkpointer = await self._context.__aenter__()
            await self.checkpointer.setup()
        self.graph = build_graph(self.checkpointer)

    async def stop(self) -> None:
        if self._context: await self._context.__aexit__(None, None, None)

    async def run(self, state: dict, thread_id: str):
        return await self.graph.ainvoke(state, {"configurable": {"thread_id": thread_id}})

    async def resume(self, thread_id: str, approved: bool):
        return await self.graph.ainvoke(Command(resume={"approved": approved}), {"configurable": {"thread_id": thread_id}})


runtime = WorkflowRuntime()

