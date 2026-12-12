"""PostgreSQL index consistency checks and non-destructive vector repair."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from astrbot.api import logger

from ...storage.pg_connection import get_pool


@dataclass
class IndexStatus:
    is_consistent: bool
    documents_count: int
    bm25_count: int
    vector_count: int
    missing_in_bm25: int
    missing_in_vector: int
    needs_rebuild: bool
    reason: str


class IndexValidator:
    """Check tsvector coverage and repair missing pgvector rows in batches.

    Existing vectors are never dropped or overwritten. Changing embedding models
    requires an explicit, separately planned migration with a database backup.
    """

    def __init__(self, vec_db: Any):
        self.vec_db = vec_db
        self._rebuild_lock = asyncio.Lock()

    async def check_consistency(self) -> IndexStatus:
        row = await get_pool().fetchrow(
            """
            SELECT COUNT(*) AS documents_count,
                   COUNT(*) FILTER (WHERE d.tsv IS NOT NULL) AS bm25_count,
                   COUNT(v.doc_id) AS vector_count
            FROM documents d LEFT JOIN documents_vec v ON v.doc_id = d.id
            """
        )
        total = int(row["documents_count"])
        bm25 = int(row["bm25_count"])
        vectors = int(row["vector_count"])
        missing_bm25 = total - bm25
        missing_vectors = total - vectors
        consistent = not (missing_bm25 or missing_vectors)
        reason = ("索引状态正常" if consistent else
                  f"全文索引缺失 {missing_bm25} 条，向量缺失 {missing_vectors} 条")
        return IndexStatus(consistent, total, bm25, vectors, missing_bm25,
                           missing_vectors, not consistent, reason)

    async def get_migration_status(self) -> tuple[bool, int]:
        status = await self.check_consistency()
        return status.needs_rebuild, max(status.missing_in_bm25, status.missing_in_vector)

    async def rebuild_indexes(self, memory_engine: Any, progress_callback=None) -> dict[str, Any]:
        if self._rebuild_lock.locked():
            return {"success": False, "message": "索引修复正在进行"}
        async with self._rebuild_lock:
            try:
                return await self._repair(memory_engine, progress_callback)
            except Exception as exc:
                logger.error(f"索引修复失败: {exc}", exc_info=True)
                return {"success": False, "message": str(exc)}

    async def _repair(self, memory_engine: Any, progress_callback=None) -> dict[str, Any]:
        pool = get_pool()
        await self.vec_db._ensure_vector_dimension(pool, self.vec_db.vec_table)
        # Re-run the installed trigger for historical documents with no tsvector.
        await pool.execute("UPDATE documents SET text = text WHERE tsv IS NULL")
        options = getattr(memory_engine, "config", {}) or {}
        batch_size = max(1, min(int(options.get("index_rebuild_batch_size", 50)), 500))
        batch_delay = max(0.0, float(options.get("index_rebuild_batch_delay", 5.0)))
        initial = await self.check_consistency()
        total = initial.missing_in_vector
        processed = 0
        errors = 0
        last_id = 0
        while True:
            rows = await pool.fetch(
                """
                SELECT d.id, d.text FROM documents d
                LEFT JOIN documents_vec v ON v.doc_id = d.id
                WHERE d.id > $1 AND v.doc_id IS NULL
                ORDER BY d.id LIMIT $2
                """, last_id, batch_size,
            )
            if not rows:
                break
            for row in rows:
                last_id = int(row["id"])
                try:
                    vector = await self.vec_db._get_embedding((row["text"] or "")[:4000])
                    if len(vector) != self.vec_db.dimension:
                        raise RuntimeError("Embedding provider returned an unexpected dimension")
                    await pool.execute(
                        "INSERT INTO documents_vec (doc_id, embedding) VALUES ($1, $2::vector) "
                        "ON CONFLICT (doc_id) DO NOTHING",
                        last_id, self.vec_db._vec_to_str(vector),
                    )
                    processed += 1
                except Exception as exc:
                    errors += 1
                    logger.warning(f"向量补写失败 id={last_id}: {exc}")
                if progress_callback:
                    await progress_callback(processed + errors, total, "正在补写缺失向量")
            if batch_delay:
                await asyncio.sleep(batch_delay)
        status = await self.check_consistency()
        return {
            "success": status.is_consistent,
            "message": status.reason,
            "processed": processed,
            "errors": errors,
            "total": total,
            "partial": not status.is_consistent,
            "switched": False,
            "vector_mode": "repair",
            "failure_ratio": errors / total if total else 0,
        }
