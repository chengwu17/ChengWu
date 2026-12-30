"""向量库抽象:local 与 chroma 两种后端,统一 add/query/clear/count 接口。

- LocalStore:本地 JSON 存储 + 纯 Python 余弦检索,零额外依赖;
- ChromaStore:Chroma 持久化客户端(cosine 空间),需 pip install chromadb;
后端通过 .env 中 STORE_BACKEND 切换,调用方(检索、建库)无感知。
"""
import json

import config


def cosine(a: list[float], b: list[float]) -> float:
    """两个向量的余弦相似度,取值 [-1, 1],越接近 1 越相关。"""
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class BaseStore:
    def add(self, chunks: list[dict], vectors: list[list[float]]) -> None:
        raise NotImplementedError

    def query(self, query_vector: list[float], top_k: int) -> list[dict]:
        """返回 [{"chunk": {...}, "score": float}],按相似度降序。"""
        raise NotImplementedError

    def clear(self) -> None:
        raise NotImplementedError

    def count(self) -> int:
        raise NotImplementedError


class LocalStore(BaseStore):
    """本地 JSON 后端:片段与向量分两个文件保存。"""

    def __init__(self):
        self._chunks_path = config.CHUNKS_PATH
        self._vectors_path = config.VECTORS_PATH

    def add(self, chunks, vectors):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._chunks_path.write_text(
            json.dumps(chunks, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        self._vectors_path.write_text(json.dumps(vectors, ensure_ascii=False), encoding="utf-8")

    def clear(self):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._chunks_path.write_text("[]", encoding="utf-8")
        self._vectors_path.write_text("[]", encoding="utf-8")

    def count(self):
        if not self._chunks_path.exists():
            return 0
        return len(json.loads(self._chunks_path.read_text(encoding="utf-8")))

    def query(self, query_vector, top_k):
        chunks = json.loads(self._chunks_path.read_text(encoding="utf-8"))
        vectors = json.loads(self._vectors_path.read_text(encoding="utf-8"))
        scored = sorted(
            ((cosine(query_vector, vec), chunk) for vec, chunk in zip(vectors, chunks)),
            key=lambda item: item[0],
            reverse=True,
        )
        return [{"chunk": chunk, "score": round(score, 4)} for score, chunk in scored[:top_k]]


class ChromaStore(BaseStore):
    """Chroma 持久化后端(cosine 空间,相似度与 local 后端口径一致)。"""

    def __init__(self):
        import chromadb
        self._client = chromadb.PersistentClient(path=str(config.DATA_DIR / "chroma_db"))
        self._col = self._client.get_or_create_collection(
            "oral_kb", metadata={"hnsw:space": "cosine"}
        )

    def add(self, chunks, vectors):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._col.upsert(
            ids=[c["id"] for c in chunks],
            embeddings=vectors,
            documents=[c["text"] for c in chunks],
            metadatas=[
                {"doc": str(c["doc"]), "section": str(c["section"]),
                 "year": str(c["year"]), "org": str(c["org"])}
                for c in chunks
            ],
        )

    def clear(self):
        ids = self._col.get()["ids"]
        if ids:
            self._col.delete(ids=ids)

    def count(self):
        return self._col.count()

    def query(self, query_vector, top_k):
        res = self._col.query(
            query_embeddings=[query_vector],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )
        out = []
        for text, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
            score = 1.0 - float(dist)  # cosine 空间: distance = 1 - cosine
            out.append({
                "chunk": {
                    "text": text,
                    "doc": meta.get("doc", ""),
                    "section": meta.get("section", ""),
                    "year": meta.get("year", ""),
                    "org": meta.get("org", ""),
                },
                "score": round(max(score, -1.0), 4),
            })
        return out


def get_store(backend: str = None) -> BaseStore:
    backend = backend or config.STORE_BACKEND
    if backend == "chroma":
        return ChromaStore()
    return LocalStore()
