from unittest.mock import AsyncMock, patch

import pytest

from app.services.vector_store import search


@pytest.mark.asyncio
async def test_qdrant_search_always_filters_authenticated_user():
    fake = AsyncMock()
    fake.query_points.return_value.points = []
    with patch("app.services.vector_store.ensure_collection", AsyncMock()), patch("app.services.vector_store.embed_texts", AsyncMock(return_value=[[0.0] * 384])), patch("app.services.vector_store.client", return_value=fake):
        await search("user-a", "query")
    kwargs = fake.query_points.await_args.kwargs
    condition = kwargs["query_filter"].must[0]
    assert condition.key == "user_id" and condition.match.value == "user-a"

