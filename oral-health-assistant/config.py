"""全局配置:模型服务、检索与切分参数。全部可用系统环境变量或 .env 覆盖。"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")  # .env 不存在时静默跳过;系统环境变量优先

# ---- 模型服务(OpenAI 兼容接口)----
BASE_URL = os.getenv(
    "BASE_URL",
    "https://ws-cypqg1edf1fvzqa5.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
)
API_KEY = os.getenv("OPENAI_API_KEY", "")
MODEL_CHAT = os.getenv("MODEL_CHAT", "deepseek-v4.1-flash")
MODEL_EMBEDDING = os.getenv("MODEL_EMBEDDING", "text-embedding-v4")

# ---- 数据路径 ----
CORPUS_DIR = BASE_DIR / "corpus"
FAQ_PATH = CORPUS_DIR / "faq.json"
DATA_DIR = BASE_DIR / "data"
CHUNKS_PATH = DATA_DIR / "chunks.json"
VECTORS_PATH = DATA_DIR / "vectors.json"

# ---- 向量库后端:local(JSON+余弦检索,零依赖) | chroma(需 pip install chromadb)----
STORE_BACKEND = os.getenv("STORE_BACKEND", "local")

# ---- 切分与检索参数(答辩要能解释为什么这样定)----
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "400"))        # 片段字符数:口腔科普单节多在这个量级
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "60"))   # 相邻片段重叠字符,防止句子被切断
TOP_K = int(os.getenv("TOP_K", "5"))                    # 每次取前 5 个最相关片段
SCORE_THRESHOLD = float(os.getenv("SCORE_THRESHOLD", "0.40"))  # 余弦相似度阈值,低于则拒答(实测确定:命中用例最低0.59,无关问题最高0.38,取0.40留安全边际)
MAX_HISTORY_TURNS = int(os.getenv("MAX_HISTORY_TURNS", "3"))    # 保留最近 3 轮对话上下文
