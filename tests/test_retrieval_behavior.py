import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from ama_memory_test_plugin.core.retrieval.hybrid_retriever import HybridRetriever
from ama_memory_test_plugin.core.retrieval.rrf_fusion import RRFFusion


@pytest.mark.asyncio
async def test_timeout_in_one_route_keeps_other_results():
    async def slow(*args, **kwargs):
        await asyncio.sleep(0.2)
        return []
    item = SimpleNamespace(doc_id=1, score=0.9, content="memory", metadata={})
    bm25 = SimpleNamespace(search=slow)
    vector = SimpleNamespace(search=AsyncMock(return_value=[item]))
    retriever = HybridRetriever(bm25, vector, RRFFusion(), {"retrieval_timeout_seconds": 0.01})
    assert [result.doc_id for result in await retriever.search("query", k=5)] == [1]


def test_dirty_numeric_metadata_does_not_abort_weighting():
    from ama_memory_test_plugin.core.retrieval.rrf_fusion import FusedResult
    retriever = HybridRetriever(None, None, RRFFusion())
    items = [FusedResult(1, 0.1, 0.5, None, "memory", {"importance": "bad", "create_time": "bad"})]
    assert len(retriever._apply_weighting(items, 100.0)) == 1
