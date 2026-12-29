"""向量化:调用 OpenAI 兼容接口生成向量,结果缓存到 data/(避免重复调用计费)。"""
import json
import time

from openai import OpenAI

import config


def get_client() -> OpenAI:
    if not config.API_KEY:
        raise RuntimeError(
            "未找到 OPENAI_API_KEY。请在系统环境变量中设置,或复制 .env.example 为 .env 并填写后重试。"
        )
    return OpenAI(api_key=config.API_KEY, base_url=config.BASE_URL)


def embed_texts(texts: list[str], batch_size: int = 8, retries: int = 2) -> list[list[float]]:
    """分批调用 embeddings 接口,失败自动重试。返回与输入等长的向量列表。"""
    client = get_client()
    vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        for attempt in range(retries + 1):
            try:
                resp = client.embeddings.create(model=config.MODEL_EMBEDDING, input=batch)
                vectors.extend(item.embedding for item in resp.data)
                print(f"  已向量化 {min(i + batch_size, len(texts))}/{len(texts)} 个片段")
                break
            except Exception as exc:
                if attempt == retries:
                    raise RuntimeError(
                        f"向量化失败(模型 {config.MODEL_EMBEDDING}):{exc}\n"
                        "请检查 .env 中 MODEL_EMBEDDING 是否为账号已开通的模型。"
                    ) from exc
                time.sleep(2 * (attempt + 1))
    return vectors


def save_index(chunks: list[dict], vectors: list[list[float]]) -> None:
    """把片段与向量落盘到 data/。"""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.CHUNKS_PATH.write_text(
        json.dumps(chunks, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    config.VECTORS_PATH.write_text(json.dumps(vectors, ensure_ascii=False), encoding="utf-8")


def load_index() -> tuple[list[dict], list[list[float]]]:
    """读取已建好的索引;不存在时抛出提示。"""
    if not config.CHUNKS_PATH.exists() or not config.VECTORS_PATH.exists():
        raise FileNotFoundError("索引不存在,请先运行 python build_index.py 完成建库。")
    chunks = json.loads(config.CHUNKS_PATH.read_text(encoding="utf-8"))
    vectors = json.loads(config.VECTORS_PATH.read_text(encoding="utf-8"))
    return chunks, vectors
