from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from ama_memory_test_plugin.core.retrieval.dual_route_retriever import DualRouteRetriever


@pytest.mark.asyncio
async def test_dual_route_keeps_document_results_when_graph_fails():
    item = SimpleNamespace(doc_id=1, final_score=0.8)
    doc = SimpleNamespace(search=AsyncMock(return_value=[item]))
    graph = SimpleNamespace(search=AsyncMock(side_effect=RuntimeError("unavailable")))
    retriever = DualRouteRetriever(doc, graph, AsyncMock())
    assert await retriever.search("query") == [item]
