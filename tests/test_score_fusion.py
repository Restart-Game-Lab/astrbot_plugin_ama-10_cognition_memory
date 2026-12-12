from ama_memory_test_plugin.core.retrieval.rrf_fusion import BM25Result, RRFFusion, VectorResult


def test_score_fusion_rewards_cross_route_agreement():
    bm25 = [BM25Result(1, 0.9, "a", {}), BM25Result(2, 0.8, "b", {})]
    vectors = [VectorResult(1, 0.9, "a", {}), VectorResult(3, 0.8, "c", {})]
    results = RRFFusion().fuse_scores(bm25, vectors, 3, agreement_bonus=0.25)
    assert [item.doc_id for item in results] == [1, 2, 3]
    assert results[0].bm25_score == 0.9
    assert results[0].vector_score == 0.9
