import asyncio
from functools import lru_cache
from typing import TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from pydantic import BaseModel

from ..config import get_settings

T = TypeVar("T", bound=BaseModel)
_semaphore: asyncio.Semaphore | None = None


def _limit() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(get_settings().max_concurrent_llm_requests)
    return _semaphore


@lru_cache
def chat_model() -> ChatGroq:
    settings = get_settings()
    settings.require_ai()
    return ChatGroq(api_key=settings.groq_api_key, model=settings.groq_model, temperature=0, max_retries=2)


async def structured(schema: type[T], system: str, content: str) -> T:
    model = chat_model().with_structured_output(schema, method="json_schema", strict=True)
    async with _limit():
        return await model.ainvoke([SystemMessage(content=system), HumanMessage(content=content)])


async def text(system: str, content: str) -> str:
    async with _limit():
        response = await chat_model().ainvoke([SystemMessage(content=system), HumanMessage(content=content)])
    return str(response.content)

