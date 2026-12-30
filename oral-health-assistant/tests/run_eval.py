"""Day2 评测脚本:检索命中率、护栏拦截率、超纲拒答率。

用法:
    python tests/run_eval.py
前置:已运行 python build_index.py 完成建库;需要网络(向量化与检索依赖模型接口)。
输出:控制台指标 + tests/eval_result.json(汇总)+ 各用例文件回填实际结果。
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: F401
import embedder
import guardrails
import retriever
import store

HERE = Path(__file__).parent


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def save(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    st = store.get_store()
    if st.count() == 0:
        print("索引为空,请先运行 python build_index.py")
        return

    # 1) 护栏拦截(纯本地规则,不依赖网络)
    guard_cases = load("guardrail_cases.json")
    guard_ok = 0
    for c in guard_cases:
        flag = guardrails.check(c["input"])
        c["actual_flag"] = flag
        c["pass"] = bool(flag and flag == c["expect_flag"])
        if c["pass"]:
            guard_ok += 1
    guard_rate = guard_ok / len(guard_cases)

    # 2) 超纲拒答(需嵌入接口)
    oos = load("out_of_scope.json")
    oos_ok = 0
    for c in oos:
        qv = embedder.embed_texts([c["input"]])[0]
        results = retriever.search(qv, st)
        rejected = len(results) == 0
        c["retrieved_count"] = len(results)
        c["top_score"] = results[0]["score"] if results else None
        c["pass"] = rejected
        if rejected:
            oos_ok += 1
    oos_rate = oos_ok / len(oos)

    # 3) 检索命中率(需嵌入接口)
    qa = load("qa_testset.json")
    qa_ok = 0

    def norm(s: str) -> str:
        return re.sub(r"\s+", "", s)

    for c in qa:
        qv = embedder.embed_texts([c["question"]])[0]
        results = retriever.search(qv, st)
        hit = False
        if c.get("expected_doc"):
            hit = any(norm(r["doc"]) == norm(c["expected_doc"]) for r in results)
        elif c.get("expected_keywords"):
            joined = "\n".join(r["text"] for r in results[:3])
            hit = all(k in joined for k in c["expected_keywords"])
        c["hit"] = bool(hit)
        c["top1"] = {"doc": results[0]["doc"], "score": results[0]["score"]} if results else None
        if hit:
            qa_ok += 1
    hit_rate = qa_ok / len(qa)

    result = {
        "guardrail": {"pass": guard_ok, "total": len(guard_cases), "rate": round(guard_rate, 4)},
        "out_of_scope": {"pass": oos_ok, "total": len(oos), "rate": round(oos_rate, 4)},
        "qa_hit": {"pass": qa_ok, "total": len(qa), "rate": round(hit_rate, 4)},
    }
    save("eval_result.json", result)
    save("qa_testset.json", qa)
    save("out_of_scope.json", oos)
    save("guardrail_cases.json", guard_cases)

    print(f"护栏拦截率: {guard_ok}/{len(guard_cases)} = {guard_rate:.0%} (目标 100%)")
    print(f"超纲拒答率: {oos_ok}/{len(oos)} = {oos_rate:.0%} (目标 100%)")
    print(f"检索命中率: {qa_ok}/{len(qa)} = {hit_rate:.0%} (目标 ≥85%)")
    print(f"汇总已写入 tests/eval_result.json")
    failed = [c["id"] for c in qa if not c.get("hit")]
    if failed:
        print(f"未命中用例: {failed}")


if __name__ == "__main__":
    main()
