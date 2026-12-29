"""检索:余弦相似度 + 相似度阈值 + Top-K。纯 Python 实现,方便答辩讲清原理。"""
import config


def cosine(a: list[float], b: list[float]) -> float:
    """两个向量的余弦相似度,取值 [-1, 1],越接近 1 越相关。"""
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def search(query_vector: list[float], chunks: list[dict], vectors: list[list[float]],
           top_k: int = None, threshold: float = None) -> list[dict]:
    """在全部片段中找与查询最相关的 Top-K 个片段,低于阈值一律丢弃(宁可拒答不可乱答)。"""
    top_k = top_k or config.TOP_K
    threshold = threshold if threshold is not None else config.SCORE_THRESHOLD
    scored = [
        (score, chunk)
        for score, chunk in (
            (cosine(query_vector, vec), chunk) for vec, chunk in zip(vectors, chunks)
        )
        if score >= threshold
    ]
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "text": chunk["text"],
            "score": round(score, 4),
            "doc": chunk["doc"],
            "section": chunk["section"],
            "year": chunk.get("year", ""),
        }
        for score, chunk in scored[:top_k]
    ]
