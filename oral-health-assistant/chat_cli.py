"""命令行最小闭环:提问 — 检索 — 回答(含护栏拦截与拒答兜底)。

用法:
    python chat_cli.py
输入 exit / 退出 结束。
"""
import sys

import config
import embedder
import generator
import guardrails
import retriever
import store
import agent


def _setup_console():
    """Windows 控制台默认 GBK,中文输出需切到 UTF-8,避免乱码。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def main():
    _setup_console()
    print("=" * 60)
    print("口腔健康咨询助手")
    print("免责声明:本系统仅提供健康科普与就医指引,不构成诊断、治疗或处方建议。")
    print("输入 exit 或 退出 结束对话。")
    print("=" * 60)

    ag = agent.Agent()
    history: list[dict] = []

    while True:
        try:
            question = input("\n你 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见!")
            break
        if question.lower() in {"exit", "quit", "退出"}:
            print("再见!")
            break
        if not question:
            continue

        # 1) 护栏:急症红旗拦截,不进入检索与生成
        flag = guardrails.check(question)
        if flag:
            print(f"\n[护栏命中:{flag}]")
            print(guardrails.EMERGENCY_REPLY)
            continue

        # 2) Agent 编排:意图路由 → 工具链 → 生成
        res = ag.handle(question, history)
        print(f"\n[意图:{res['intent_label']} 命中:{res['reason']}]")
        if res["tool_calls"]:
            trace = " → ".join(t["name"] for t in res["tool_calls"])
            print(f"[工具调用链:{trace}]")
        if res["retrieved"]:
            print("[检索片段]")
            for i, item in enumerate(res["retrieved"], 1):
                preview = item["text"][:60].replace("\n", " ")
                print(f"  {i}. 相似度 {item['score']} 《{item['doc']}》「{item['section']}」:{preview}…")
        answer = res["answer"]
        print(f"\n助手 > {answer}")
        if res["citations"]:
            print("\n引用来源:\n" + "\n".join(res["citations"]))

        # 4) 多轮上下文:保留最近 N 轮
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": answer})
        limit = config.MAX_HISTORY_TURNS * 2
        if len(history) > limit:
            history = history[-limit:]


if __name__ == "__main__":
    main()
