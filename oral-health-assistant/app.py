"""FastAPI 接入层:POST /api/chat + 内置简易网页(static/index.html)。

运行:
    python -m uvicorn app:app --port 8000
浏览器打开 http://127.0.0.1:8000
"""
import config
import embedder
import generator
import guardrails
import retriever
import store
import agent

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="口腔健康咨询助手")

# ---- 启动时加载索引与模型客户端;失败则接口返回明确错误 ----
_INDEX_OK = False
_STORE = None
_CLIENT = None
_AGENT = None
try:
    _STORE = store.get_store()
    _INDEX_OK = _STORE.count() > 0
    _CLIENT = embedder.get_client()
    if _INDEX_OK:
        _AGENT = agent.Agent()
except FileNotFoundError:
    print("提示:索引未建立,请先运行 python build_index.py")
except RuntimeError as exc:
    print(f"警告: {exc}")

app.mount("/static", StaticFiles(directory=config.BASE_DIR / "static"), name="static")

SESSIONS: dict[str, list[dict]] = {}  # session_id -> 最近若干轮对话


class ChatRequest(BaseModel):
    message: str
    session_id: str = "demo"


@app.get("/")
def index():
    return FileResponse(config.BASE_DIR / "static" / "index.html")


@app.get("/api/health")
def health():
    return {"ok": _INDEX_OK, "chat_model": config.MODEL_CHAT, "embedding_model": config.MODEL_EMBEDDING}


@app.post("/api/chat")
def chat(req: ChatRequest):
    base = {"answer": "", "citations": [], "retrieved": [], "guardrail": False, "error": ""}
    if not _INDEX_OK:
        base["error"] = "索引未建立,请先运行 python build_index.py"
        return base
    message = req.message.strip()
    if not message:
        base["error"] = "消息为空"
        return base

    # 1) 护栏:急症红旗拦截,不进入检索与生成
    flag = guardrails.check(message)
    if flag:
        base.update({"answer": guardrails.EMERGENCY_REPLY, "guardrail": True, "error": f"护栏命中:{flag}"})
        return base

    # 2) Agent 编排:意图路由 → 工具链 → 生成
    history = SESSIONS.setdefault(req.session_id, [])[-config.MAX_HISTORY_TURNS * 2:]
    res = _AGENT.handle(message, history, req.session_id)

    # 3) 会话留痕(多轮上下文)
    SESSIONS.setdefault(req.session_id, []).extend([
        {"role": "user", "content": message},
        {"role": "assistant", "content": res["answer"]},
    ])

    return {
        "answer": res["answer"],
        "intent": res["intent"],
        "intent_label": res["intent_label"],
        "reason": res["reason"],
        "tool_calls": res["tool_calls"],
        "citations": res["citations"],
        "retrieved": res["retrieved"],
        "guardrail": False,
        "error": "",
    }
