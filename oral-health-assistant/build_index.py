"""一键建库:种子文档 → 切分 → 向量化 → 落盘 data/。

用法:
    python build_index.py        # 首次建库或语料变更后重建(会覆盖 data/ 缓存)
"""
import sys

import chunker
import config
import embedder


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(f"1/3 加载语料目录: {config.SEED_DIR}")
    documents = chunker.load_documents()
    if not documents:
        print("没有找到任何文档,请确认 seed_docs/ 目录下有 .md 或 .txt 文件。")
        return
    for doc in documents:
        print(f"   - 《{doc['doc']}》 {doc['year']} 年,{len(doc['sections'])} 节")
    chunks = chunker.build_chunks()
    print(f"2/3 切分完成:共 {len(chunks)} 个片段"
          f"(片段 {config.CHUNK_SIZE} 字符,重叠 {config.CHUNK_OVERLAP} 字符)")
    print(f"3/3 向量化中(模型 {config.MODEL_EMBEDDING})…")
    vectors = embedder.embed_texts([c["text"] for c in chunks])
    embedder.save_index(chunks, vectors)
    print(f"完成!索引已保存到:")
    print(f"   {config.CHUNKS_PATH}")
    print(f"   {config.VECTORS_PATH}")
    print("现在可以运行 python chat_cli.py,或 python -m uvicorn app:app --port 8000 打开网页。")


if __name__ == "__main__":
    main()
