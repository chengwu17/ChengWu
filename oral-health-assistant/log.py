"""链路日志:JSONL 落盘,记录意图、检索、工具调用与生成结果(答辩"可解释证据"之一)。

日志文件:data/logs/chain_log_YYYY-MM-DD.jsonl(本地数据,不入库;提交材料用《Agent路由与工具说明》中的日志样例)。
"""
import json
import time
from pathlib import Path

import config

LOG_DIR = config.DATA_DIR / "logs"


def _log_file() -> Path:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    return LOG_DIR / f"chain_log_{time.strftime('%Y-%m-%d')}.jsonl"


def log_record(record: dict) -> None:
    """追加一条记录;自动带时间戳。"""
    record = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), **record}
    with _log_file().open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def log_request(session_id, message, intent, intent_hit, tools_calls, answer, ms):
    log_record({
        "type": "request",
        "session_id": session_id,
        "message": message,
        "intent": intent,
        "intent_hit": intent_hit,
        "tools": tools_calls,
        "answer_preview": answer[:120],
        "ms": ms,
    })
