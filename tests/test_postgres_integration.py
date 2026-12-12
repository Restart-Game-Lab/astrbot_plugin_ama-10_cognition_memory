"""Integration tests against a disposable PostgreSQL database with pgvector.

Set TEST_PG_DSN only to a disposable database: the livingmemory schema is reset.
"""
import os
from types import SimpleNamespace

import asyncpg
import pytest
import pytest_asyncio

from ama_memory_test_plugin.storage import pg_connection
from ama_memory_test_plugin.storage.db_migration import DBMigration
from ama_memory_test_plugin.storage.graph_store import GraphStore
from ama_memory_test_plugin.storage.pg_vec_db import PgVecDB
from ama_memory_test_plugin.core.models.graph_models import GraphNode, GraphEdge, GraphEntry
from ama_memory_test_plugin.core.validators.index_validator import IndexValidator

DSN = os.getenv("TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_PG_DSN is not configured")


@pytest_asyncio.fixture
async def pool():
    admin = await asyncpg.connect(DSN)
    await admin.execute("DROP SCHEMA IF EXISTS livingmemory CASCADE")
    await admin.close()
    pg_connection.set_search_path("livingmemory")
    db = await pg_connection.init_pool(DSN, min_size=1, max_size=5)
    await DBMigration("").ensure_schema(db)
    yield db
    await pg_connection.close_pool()
    admin = await asyncpg.connect(DSN)
    await admin.execute("DROP SCHEMA IF EXISTS livingmemory CASCADE")
    await admin.close()


@pytest.mark.asyncio
async def test_dimension_checks_and_index_repair_do_not_erase_vectors(pool):
    db = PgVecDB(dimension=3)
    db._get_embedding = lambda text: _embedding(text)
    first = await db.insert("A" * 5000)
    assert len(await pool.fetchval("SELECT text FROM documents WHERE id = $1", first)) == 5000
    await pool.execute("INSERT INTO documents (doc_id, text) VALUES ('missing', 'hello')")
    validator = IndexValidator(db)
    assert (await validator.check_consistency()).missing_in_vector == 1
    result = await validator.rebuild_indexes(SimpleNamespace(config={"index_rebuild_batch_delay": 0}))
    assert result["success"] and result["processed"] == 1
    assert await pool.fetchval("SELECT count(*) FROM documents_vec") == 2
    mismatch = PgVecDB(dimension=4)
    with pytest.raises(RuntimeError):
        await mismatch._ensure_vector_dimension(pool, "documents_vec")
    assert await pool.fetchval("SELECT count(*) FROM documents_vec") == 2


async def _embedding(text):
    return [0.1, 0.2, 0.3]


@pytest.mark.asyncio
async def test_shared_graph_edge_survives_owner_deletion(pool):
    graph = GraphStore("")
    left = GraphNode("person", "A", "A")
    right = GraphNode("topic", "B", "B")
    nodes = {left.node_key: await graph.upsert_node(left), right.node_key: await graph.upsert_node(right)}
    first_edge = GraphEdge(left.node_key, right.node_key, "likes", 1)
    edge_id = await graph.add_edge(first_edge, nodes)
    entry = GraphEntry("entry-2", 2, None, None, "fact", "A likes B", node_keys=list(nodes), relation_type="likes")
    entry_id = await graph.add_entry(entry, nodes, edge_id=edge_id)
    await graph.delete_memory(1)
    row = await pool.fetchrow("SELECT e.source_memory_id, g.source_memory_id AS owner FROM graph_entries e JOIN graph_edges g ON g.id=e.edge_id WHERE e.id=$1", entry_id)
    assert row["source_memory_id"] == row["owner"] == 2


@pytest.mark.asyncio
async def test_search_path_is_restored_on_each_checkout(pool):
    for _ in range(3):
        async with pool.acquire() as conn:
            assert (await conn.fetchval("SHOW search_path")).startswith("livingmemory")
