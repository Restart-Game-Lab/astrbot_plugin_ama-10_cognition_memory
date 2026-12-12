import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from ama_memory_test_plugin.storage.pg_vec_db import PgVecDB
from ama_memory_test_plugin.core.processors.memory_processor import MemoryProcessor
from ama_memory_test_plugin.core.retrieval.vector_retriever import VectorRetriever
from ama_memory_test_plugin.core.utils.injection_adapter import InjectionAdapter


@pytest.mark.asyncio
@pytest.mark.parametrize("typmod,mismatch,should_fail", [(1024, False, False), (768, False, True), (-1, False, False), (-1, True, True)])
async def test_dimension_check_never_modifies_vectors(typmod, mismatch, should_fail):
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value={"atttypmod": typmod}),
                           fetchval=AsyncMock(return_value=mismatch), execute=AsyncMock())
    db = PgVecDB(dimension=1024)
    if should_fail:
        with pytest.raises(RuntimeError, match="保留原有向量"):
            await db._ensure_vector_dimension(pool, "documents_vec")
    else:
        await db._ensure_vector_dimension(pool, "documents_vec")
    pool.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_vector_retriever_keeps_full_document():
    db = SimpleNamespace(insert=AsyncMock(return_value=1))
    content = "记" * 5000
    assert await VectorRetriever(db).add_document(content) == 1
    assert db.insert.await_args.kwargs["content"] == content


def test_json_repair_preserves_literal_backslashes_and_multiline_json():
    processor = MemoryProcessor()
    repaired = processor._try_fix_json('{\n "summary": "路径 C:\\Users",\n "key_facts": [],\n}')
    assert json.loads(repaired)["summary"] == r"路径 C:\Users"


def test_invalid_json_does_not_create_partial_fact():
    with pytest.raises(ValueError):
        MemoryProcessor()._parse_llm_response('prefix {"summary": "他说 "秘密"', False)


@pytest.mark.parametrize("mode", ["system_prompt", "user_message_before", "user_message_after", "fake_tool_call", "fake_tool_call_deepseek_v4"])
def test_deprecated_injection_modes_resolve_to_temp_append(mode):
    assert InjectionAdapter().resolve(None, mode)[0] == "extra_user_content"
