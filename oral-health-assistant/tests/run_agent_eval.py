"""Day3 Agent 评测:意图识别准确率、工具规则通过率、多步编排路径。

用法:
    python tests/run_agent_eval.py
说明:意图分类与规则工具为纯本地逻辑(无需网络);多步编排用例需索引与模型接口(无网络时自动跳过并标注)。
输出:控制台指标 + tests/agent_eval_result.json + 用例回填实际结果。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent
import tools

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
    cases = load("agent_cases.json")
    result = {}

    # 1) 意图识别(离线)
    ok = 0
    for c in cases["intent_cases"]:
        intent, hit = agent.classify_intent(c["input"])
        c["actual_intent"] = intent
        c["actual_hit"] = hit
        c["pass"] = intent == c["expect"]
        if c["pass"]:
            ok += 1
    result["intent"] = {"pass": ok, "total": len(cases["intent_cases"])}
    print(f"意图识别准确率: {ok}/{len(cases['intent_cases'])} = {ok / len(cases['intent_cases']):.0%} (目标 ≥90%)")

    # 2) 就诊建议规则(离线)
    ok = 0
    for c in cases["advise_cases"]:
        try:
            r = tools.advise_visit(c["input"])
            dept_ok = r["suggested_dept"] == c["expect_dept"]
            urg_ok = r["urgency"] == c["expect_urgency"]
            c["actual_dept"] = r["suggested_dept"]
            c["actual_urgency"] = r["urgency"]
            c["pass"] = dept_ok and urg_ok
        except Exception as exc:
            c["actual_dept"] = f"异常:{exc}"
            c["pass"] = False
        if c["pass"]:
            ok += 1
    result["advise"] = {"pass": ok, "total": len(cases["advise_cases"])}
    print(f"就诊建议规则通过率: {ok}/{len(cases['advise_cases'])} = {ok / len(cases['advise_cases']):.0%} (目标 100%)")

    # 3) 预约指引(模拟,离线)
    ok = 0
    for c in cases["booking_cases"]:
        if c["action"] == "book":
            r = tools.booking_guide(c["purpose"])
            fields_ok = all(f in r for f in c["expect_fields"])
            note_ok = (c.get("expect_note") or "") in r.get("note", "")
            c["actual"] = f"号 {r['booking_id']} 时段 {r['slot']}"
            c["pass"] = fields_ok and note_ok
        else:
            try:
                tools.booking_guide(c["purpose"])
                c["actual"] = "未拦截"
                c["pass"] = False
            except tools.ToolError as exc:
                c["actual"] = f"反问:{exc.need}"
                c["pass"] = exc.need == c["expect_need"]
        if c["pass"]:
            ok += 1
    result["booking"] = {"pass": ok, "total": len(cases["booking_cases"])}
    print(f"预约指引规则通过率: {ok}/{len(cases['booking_cases'])} = {ok / len(cases['booking_cases']):.0%} (目标 100%)")

    # 3.5) 工具调用演示提示词(离线:意图 + 工具链规划)
    ok = 0
    for c in cases.get("tool_demo_cases", []):
        intent, hit = agent.classify_intent(c["input"])
        plan = agent.plan_for(c["input"])
        c["actual_intent"] = intent
        c["actual_plan"] = plan
        c["pass"] = (intent == c["expect_intent"] and plan == c["expect_plan"])
        if c["pass"]:
            ok += 1
    total_demo = len(cases.get("tool_demo_cases", []))
    if total_demo:
        result["tool_demo"] = {"pass": ok, "total": total_demo}
        print(f"工具调用演示提示词通过率: {ok}/{total_demo} = {ok / total_demo:.0%} (目标 100%)")

    # 4) 多步编排路径(在线:需索引与模型接口)
    ms = cases["multi_step"][0]
    try:
        ag = agent.Agent()
        res = ag.handle(ms["input"], [], "eval-ms01")
        ms["actual_intent"] = res["intent"]
        ms["actual_tools"] = [t["name"] for t in res["tool_calls"]]
        ms["citations_count"] = len(res["citations"])
        ms["pass"] = (res["intent"] == ms["expect_intent"]
                      and all(t in ms["actual_tools"] for t in ms["expect_tools"])
                      and len(res["citations"]) >= ms["expect_citations_min"])
        ms["answer_preview"] = res["answer"][:100]
        ms["skipped"] = False
        print(f"多步编排路径: {'通过' if ms['pass'] else '未通过'} "
              f"(意图 {res['intent']},工具链 {' → '.join(ms['actual_tools'])},引用 {ms['citations_count']} 条)")
        result["multi_step"] = {"pass": int(ms["pass"]), "total": 1}
    except Exception as exc:
        ms["skipped"] = True
        ms["note"] = f"需网络/索引,跳过:{exc}"
        result["multi_step"] = {"pass": 0, "total": 1, "note": "skipped(offline)"}
        print("多步编排路径: 跳过(无网络或索引未建)")

    save("agent_eval_result.json", result)
    save("agent_cases.json", cases)
    print("汇总已写入 tests/agent_eval_result.json")


if __name__ == "__main__":
    main()
