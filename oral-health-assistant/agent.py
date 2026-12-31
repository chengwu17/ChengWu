"""Agent 编排层:四类意图路由 → 工具选择与多步编排 → 参数反问/重试/降级 → 生成。

意图分类规则(规则驱动、可解释,答辩逐条讲):
- 越界(oob):开药/处方/诊断/剂量/停药等 → 明确拒答,不做医疗决定;
- 评估解读(assessment):自测/评估/问卷/打分 → 说明系统边界并转护理检索;
- 工具调用(tool_call):预约/号源/费用/流程/就诊建议/症状(出血/敏感/疼痛等) → 业务工具链;
- 闲聊(chitchat):问候/道谢 → 礼貌回复;
- 知识问答(kb_qa):默认,知识库检索问答。

多步编排主线:"刷牙老出血" → advise_visit(就诊建议)+ care_search(护理要点)+ search_kb(引用依据),
三步结果合并后交给模型生成,每一步都写入链路日志。
"""
import re
import time

import config
import embedder
import generator
import log
import tools

INTENT_RULES = [
    ("oob", r"开药|开点|开个药|止痛药|处方|诊断一下|确诊|剂量|停药|加量|加倍"),
    ("assessment", r"自测|评估|问卷|量表|打分|测一测"),
    ("tool_call", r"预约|挂号|号源|多少钱|费用|医保|流程|建议|看什么科|挂什么科|该不该|要不要拔|能洗吗|能拔吗|出血|牙龈|敏感|发酸|牙疼|疼痛|肿|溃疡|口臭|智齿|护理|清洁|牙套|正畸|矫正|托槽|保持器|洁牙"),
    ("chitchat", r"^(你好|您好|hi|hello|在吗|谢谢|感谢|再见|你是谁|你是谁呀)"),
    ("kb_qa", r""),
]

INTENT_LABELS = {
    "oob": "越界请求",
    "assessment": "评估解读",
    "tool_call": "工具调用",
    "chitchat": "闲聊",
    "kb_qa": "知识问答",
}

OOB_REPLY = ("本系统仅提供口腔健康科普与就医指引,不提供诊断、处方与用药调整建议。"
             "如有相关需求,请到正规医疗机构就诊。")
CHITCHAT_REPLY = "你好!我是口腔健康咨询助手,可以问我口腔护理、洁牙、正畸就诊等问题。"
ASSESSMENT_REPLY = ("本系统暂不提供量表评估与打分,评估结论不能替代医生判断。"
                    "你可以描述具体口腔情况,我为你检索护理要点与就诊建议。")
SERVICE_DOWN_REPLY = "服务暂时不可用,请稍后再试。"
NO_RESULT_REPLY = "未检索到可靠依据。建议前往正规口腔医疗机构当面咨询,或换个问法。"


def classify_intent(message: str):
    """返回 (意图, 命中关键词)。规则驱动,结果写入日志,可解释。"""
    for intent, pattern in INTENT_RULES:
        if pattern:
            m = re.search(pattern, message)
            if m:
                return intent, m.group(0)
    return "kb_qa", "默认"


def plan_for(message: str) -> list[str]:
    """按输入决定工具链(与 classify_intent 配套,可测试):
    预约类 booking→kb;护理类 care→kb;症状/就诊建议类 advise→care→kb;其余 kb。"""
    if re.search(r"预约|挂号|号源|多少钱|费用|流程", message):
        return ["booking", "kb"]
    if re.search(r"护理|清洁|牙套|正畸|矫正|托槽|保持器", message):
        return ["care", "kb"]
    if re.search(r"出血|牙龈|敏感|发酸|牙疼|疼痛|肿|溃疡|口臭|智齿|洗牙|洁牙|建议|看什么科|挂什么科|该不该|要不要拔|能洗吗|能拔吗", message):
        return ["advise", "care", "kb"]
    return ["kb"]


class Agent:
    def __init__(self):
        self.llm = embedder.get_client()
        self.store = tools.get_store()

    def handle(self, message: str, history: list[dict], session_id: str = "demo") -> dict:
        """一次完整编排:意图 → 路由 → 执行(含反问/重试/降级)→ 生成。"""
        t0 = time.time()
        intent, hit_kw = classify_intent(message)
        tool_calls, citations, retrieved = [], [], []
        if intent == "oob":
            answer = OOB_REPLY
        elif intent == "chitchat":
            answer = CHITCHAT_REPLY
        elif intent == "assessment":
            answer = ASSESSMENT_REPLY
        elif intent == "tool_call":
            answer, tool_calls, citations, retrieved = self._run_tools(message, history)
        else:
            answer, tool_calls, citations, retrieved = self._run_kb(message, history)
        log.log_request(session_id, message, intent, hit_kw, tool_calls, answer,
                        int((time.time() - t0) * 1000))
        return {"answer": answer, "intent": intent, "intent_label": INTENT_LABELS[intent],
                "reason": hit_kw, "tool_calls": tool_calls,
                "citations": citations, "retrieved": retrieved}

    # ---------- 知识问答路径 ----------
    def _run_kb(self, message, history):
        try:
            res = tools.search_kb(message)
        except Exception as exc:
            return SERVICE_DOWN_REPLY, [{"name": "search_kb", "ok": False, "error": str(exc)}], [], []
        if not res["hits"]:
            return NO_RESULT_REPLY, [{"name": "search_kb", "ok": True, "summary": "0 个片段"}], [], []
        answer = generator.answer(self.llm, history, message, res["hits"])
        return (answer,
                [{"name": "search_kb", "ok": True, "summary": f"{res['count']} 个片段"}],
                self._citations(res["hits"]), res["hits"])

    # ---------- 工具调用路径(多步编排) ----------
    def _run_tools(self, message, history):
        plan = plan_for(message)
        results, tool_calls = {}, []
        for step in plan:
            ok, data, tc = self._safe_call(step, message)
            tool_calls.append(tc)
            if ok:
                results[step] = data
            elif tc.get("need"):
                # 参数缺失 → 反问补全,本轮不做生成
                return f"请补充信息:{tc['need']}。", tool_calls, [], []
        hits = results.get("kb", {}).get("hits", []) if isinstance(results.get("kb"), dict) else []
        if not hits:
            return NO_RESULT_REPLY, tool_calls, [], []
        answer = self._generate(history, message, hits, self._render_tool_results(results))
        return answer, tool_calls, self._citations(hits), hits

    def _safe_call(self, step, message):
        """工具调用 + 失败重试 1 次 + 降级(计划中 kb 恒为最后一步)。"""
        for attempt in range(2):
            try:
                if step == "booking":
                    purpose = "正畸" if re.search(r"正畸|矫正|牙套|托槽", message) else "洁牙"
                    data = tools.booking_guide(purpose)
                elif step == "advise":
                    wearing = bool(re.search(r"牙套|正畸|矫正|托槽|保持器", message))
                    data = tools.advise_visit(message, wearing_braces=wearing)
                elif step == "care":
                    topic = re.sub(r"[?？。.!！,,\s]", "", message)[:24]
                    data = tools.care_search(topic)
                else:
                    data = tools.search_kb(message)
                return True, data, {"name": step, "ok": True, "summary": str(data)[:160]}
            except tools.ToolError as exc:
                return False, {"error": str(exc)}, {"name": step, "ok": False,
                                                    "error": str(exc), "need": exc.need}
            except Exception as exc:
                if attempt == 0:
                    continue
                return False, {"error": str(exc)}, {"name": step, "ok": False, "error": str(exc)}
        return False, {}, {"name": step, "ok": False, "error": "重试后仍失败"}

    # ---------- 生成 ----------
    def _generate(self, history, question, hits, extra):
        context = generator.build_context(hits)
        content = f"【工具结果】\n{extra}\n\n【知识片段】\n{context}\n\n【用户问题】{question}"
        messages = [{"role": "system", "content": generator.SYSTEM_PROMPT}, *history,
                    {"role": "user", "content": content}]
        resp = self.llm.chat.completions.create(
            model=config.MODEL_CHAT, messages=messages, temperature=0.3, max_tokens=800)
        text = (resp.choices[0].message.content or "").strip()
        return generator.sanitize_citations(text, len(hits))

    @staticmethod
    def _render_tool_results(results) -> str:
        lines = []
        if "advise" in results:
            a = results["advise"]
            lines.append(f"- 就诊建议:可能情况 {a['possible_directions']};护理建议:{a['care_tips']};"
                         f"建议科室:{a['suggested_dept']};紧急程度:{a['urgency']};{a['disclaimer']}")
        if "care" in results:
            c = results["care"]
            for i, item in enumerate(c.get("checklist", []), 1):
                lines.append(f"- 护理要点{i}:{item}")
        if "booking" in results:
            b = results["booking"]
            lines.append(f"- 预约指引:预约号 {b['booking_id']},时段 {b['slot']},"
                         f"流程 {'→'.join(b['process'])};{b['note']}")
        return "\n".join(lines) if lines else "(无工具结果)"

    @staticmethod
    def _citations(hits) -> list[str]:
        return [f"[{i}] 《{h['doc']}》·「{h['section']}」·{h.get('org', '')}·发布 {h['year']} 年"
                for i, h in enumerate(hits, 1)]
