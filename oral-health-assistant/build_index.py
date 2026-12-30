"""一键建库:语料(30 篇 + FAQ)→ 切分 → 向量化 → 写入向量库后端。

用法:
    python build_index.py        # 首次建库或语料变更后重建(覆盖旧索引)
后端:.env 中 STORE_BACKEND=local(默认,JSON)或 chroma(需 pip install chromadb)。
"""
import sys

import chunker
import config
import embedder
import store


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(f"1/3 加载语料目录: {config.CORPUS_DIR}")
    documents = chunker.load_documents()
    faqs = chunker.load_faqs()
    print(f"   - 文档 {len(documents)} 篇,FAQ {len(faqs)} 条")
    for doc in documents:
        print(f"     · 《{doc['doc']}》 {doc['year']} 年 · {doc['org']}")
    chunks = chunker.build_chunks()
    print(f"2/3 切分完成:共 {len(chunks)} 个片段"
          f"(片段 {config.CHUNK_SIZE} 字符,重叠 {config.CHUNK_OVERLAP} 字符)")
    print(f"3/3 向量化中(模型 {config.MODEL_EMBEDDING})…")
    vectors = embedder.embed_texts([c["text"] for c in chunks])
    st = store.get_store()
    st.clear()
    st.add(chunks, vectors)
    print(f"完成!向量库后端: {config.STORE_BACKEND},入库片段数: {st.count()}")
    print("现在可以运行 python chat_cli.py,或 python -m uvicorn app:app --port 8000 打开网页。")


if __name__ == "__main__":
    main()
