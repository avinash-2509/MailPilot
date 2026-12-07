import asyncio
import uuid
from functools import lru_cache

from qdrant_client import AsyncQdrantClient, models

from ..config import get_settings


@lru_cache
def embeddings():
    from langchain_huggingface import HuggingFaceEmbeddings
    return HuggingFaceEmbeddings(model_name=get_settings().embedding_model, model_kwargs={"device": "cpu"}, encode_kwargs={"normalize_embeddings": True})


def client() -> AsyncQdrantClient:
    s = get_settings(); return AsyncQdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key)


async def ensure_collection() -> None:
    c, s = client(), get_settings()
    if not await c.collection_exists(s.qdrant_collection):
        await c.create_collection(s.qdrant_collection, vectors_config=models.VectorParams(size=384, distance=models.Distance.COSINE))
        await c.create_payload_index(s.qdrant_collection, "user_id", models.PayloadSchemaType.KEYWORD)


async def embed_texts(values: list[str]) -> list[list[float]]:
    return await asyncio.to_thread(embeddings().embed_documents, values)


async def upsert_email(user_id: str, email_id: str, thread_id: str, subject: str, sender: str, received_at: str, category: str, content: str) -> None:
    await ensure_collection(); words = content.split(); size, overlap = 180, 25
    chunks = [" ".join(words[i:i+size]) for i in range(0, len(words), size-overlap)] or [content]
    vectors = await embed_texts(chunks)
    points = [models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{user_id}:{email_id}:{i}")), vector=v, payload={"user_id": user_id, "email_id": email_id, "thread_id": thread_id, "subject": subject, "sender": sender, "received_at": received_at, "category": category, "chunk_index": i, "content": chunk}) for i, (v, chunk) in enumerate(zip(vectors, chunks))]
    await client().upsert(get_settings().qdrant_collection, points=points, wait=True)


async def search(user_id: str, query: str, limit: int | None = None) -> list[dict]:
    await ensure_collection(); vector = (await embed_texts([query]))[0]
    result = await client().query_points(collection_name=get_settings().qdrant_collection, query=vector, query_filter=models.Filter(must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id))]), limit=limit or get_settings().rag_top_k, with_payload=True)
    return [{**(p.payload or {}), "score": p.score} for p in result.points]


async def delete_user_vectors(user_id: str) -> None:
    await client().delete(get_settings().qdrant_collection, points_selector=models.FilterSelector(filter=models.Filter(must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id))])), wait=True)

