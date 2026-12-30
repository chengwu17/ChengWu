"""检索:从向量库后端(store)查询 Top-K,再做相似度阈值过滤(宁可拒答不可乱答)。"""
import config


def search(query_vector: list[float], store, top_k: int = None, threshold: float = None) -> list[dict]:
    top_k = top_k or config.TOP_K
    threshold = threshold if threshold is not None else config.SCORE_THRESHOLD
    results = []
    for hit in store.query(query_vector, top_k):
        if hit["score"] < threshold:
            continue
        chunk = hit["chunk"]
        results.append({
            "text": chunk["text"],
            "score": hit["score"],
            "doc": chunk.get("doc", ""),
            "section": chunk.get("section", ""),
            "year": chunk.get("year", ""),
            "org": chunk.get("org", ""),
        })
    return results
