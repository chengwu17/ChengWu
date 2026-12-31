"""业务工具:search_kb、care_search、advise_visit、booking_guide(模拟)、cancel_booking。

统一约定:
- 入参缺失时抛出 ToolError(带 need 字段),由 Agent 反问补全;
- 调用失败抛异常,由 Agent 重试与降级;
- 每个工具调用自动写入链路日志;
- 所有工具均有明确入参/出参结构(答辩直接展示本文件)。
"""
import time
import uuid

import config
import embedder
import log
import retriever
import store

_STORE = None


class ToolError(Exception):
    def __init__(self, message, need=None):
        super().__init__(message)
        self.need = need


def get_store():
    global _STORE
    if _STORE is None:
        _STORE = store.get_store()
    return _STORE


def _run(name, params, func):
    """执行工具并记录链路日志;异常原样抛出交由 Agent 处理。"""
    t0 = time.time()
    try:
        result = func()
        log.log_record({"type": "tool", "name": name, "params": params,
                        "ok": True, "summary": str(result)[:200],
                        "ms": int((time.time() - t0) * 1000)})
        return result
    except Exception as exc:
        log.log_record({"type": "tool", "name": name, "params": params,
                        "ok": False, "error": str(exc),
                        "ms": int((time.time() - t0) * 1000)})
        raise


def search_kb(query: str, top_k: int = None, threshold: float = None) -> dict:
    """知识库检索工具。
    入参: query 查询语句(必填); top_k 片段数(默认5); threshold 相似度阈值(默认0.40)。
    出参: {hits: [{text, score, doc, section, year, org}], count}。"""
    if not query:
        raise ToolError("缺少查询语句", need="query")
    top_k = top_k or config.TOP_K
    threshold = threshold if threshold is not None else config.SCORE_THRESHOLD

    def _do():
        qv = embedder.embed_texts([query])[0]
        hits = retriever.search(qv, get_store(), top_k=top_k, threshold=threshold)
        return {"hits": hits, "count": len(hits)}
    return _run("search_kb", {"query": query, "top_k": top_k, "threshold": threshold}, _do)


def care_search(topic: str, user_group: str = "普通成人") -> dict:
    """护理要点检索工具。
    入参: topic 护理主题(必填); user_group 人群(普通成人/儿童/老人/正畸人群)。
    出参: {checklist: [护理要点文本], sources: [{doc, section, year, score}]}。"""
    if not topic:
        raise ToolError("缺少护理主题", need="topic")

    def _do():
        query = f"{user_group} {topic} 护理要点"
        qv = embedder.embed_texts([query])[0]
        hits = retriever.search(qv, get_store(), top_k=5)
        keep = [h for h in hits
                if any(k in h["text"] for k in ("护理", "刷牙", "牙线", "漱口", "清洁", "保健"))]
        keep = keep or hits
        return {"checklist": [h["text"] for h in keep[:3]],
                "sources": [{"doc": h["doc"], "section": h["section"],
                             "year": h["year"], "score": h["score"]} for h in keep[:3]]}
    return _run("care_search", {"topic": topic, "user_group": user_group}, _do)


# 就诊建议规则表:关键词 -> (可能方向, 护理建议, 建议科室, 紧急程度)
_ADVICE_RULES = [
    ("出血|牙龈", "可能提示牙龈炎或牙周炎(仅供参考)", "软毛牙刷+巴氏刷牙法,每日使用牙线,继续轻柔清洁", "口腔科(牙周方向)", "尽快"),
    ("洗牙|洁牙|牙石", "洁牙需求评估(仅供参考)", "就诊前告知病史;正畸人群在医生指导下定期洁治", "口腔科/洁牙门诊", "常规"),
    ("正畸|牙套|矫正|保持器|托槽", "正畸相关咨询(仅供参考)", "使用正畸专用清洁工具,进食后及时清洁", "口腔正畸科", "常规"),
    ("敏感|发酸|怕冷|怕热", "可能为牙本质敏感(仅供参考)", "使用抗敏感牙膏,避免横刷,温水漱口", "口腔科", "常规"),
    ("智齿|拔牙", "拔牙指征需医生评估(仅供参考)", "就诊时如实告知病史与用药史", "口腔科(口腔颌面外科)", "常规"),
    ("儿童|孩子|宝宝", "儿童口腔问题(仅供参考)", "家长帮助刷牙,定期检查,可涂氟与窝沟封闭", "口腔科(儿童口腔)", "尽快"),
    ("溃疡", "口腔溃疡护理(仅供参考)", "清淡饮食,避免刺激,多数1~2周自愈;超过2周不愈需就诊", "口腔科", "常规"),
    ("口臭", "口臭常见为口腔来源(仅供参考)", "有效刷牙、清洁舌苔、使用牙线、定期洁治", "口腔科", "常规"),
    ("疼痛|牙疼|肿", "需面诊明确原因(仅供参考)", "避免刺激,尽快就诊", "口腔科", "尽快"),
]


def advise_visit(symptom: str, age: str = "成人", wearing_braces: bool = False, purpose: str = "咨询") -> dict:
    """症状与就诊建议工具。
    入参: symptom 症状/需求描述(必填); age 年龄段; wearing_braces 是否戴矫治器; purpose 目的(洁牙/正畸/咨询)。
    出参: {possible_directions, care_tips, suggested_dept, urgency, disclaimer}。"""
    if not symptom:
        raise ToolError("请补充症状或需求描述", need="symptom")

    def _do():
        for keys, direction, tips, dept, urgency in _ADVICE_RULES:
            if any(k in symptom for k in keys.split("|")):
                if wearing_braces and "正畸" not in dept:
                    tips += ";正畸期间就诊请告知医生佩戴矫治器情况"
                return {"possible_directions": direction, "care_tips": tips,
                        "suggested_dept": dept, "urgency": urgency,
                        "disclaimer": "以上为就医指引,仅供参考,不构成诊断"}
        return {"possible_directions": "建议口腔科面诊,不做主观判断", "care_tips": "保持口腔清洁,尽快就诊",
                "suggested_dept": "口腔科", "urgency": "常规",
                "disclaimer": "以上为就医指引,仅供参考,不构成诊断"}
    return _run("advise_visit", {"symptom": symptom, "age": age,
                                 "wearing_braces": wearing_braces, "purpose": purpose}, _do)


_MOCK_SLOTS = [("2026-01-05", "09:00-09:30"), ("2026-01-05", "14:00-14:30"), ("2026-01-06", "10:00-10:30")]
_BOOKINGS: dict = {}


def booking_guide(purpose: str, preferred_time: str = None) -> dict:
    """洁牙/正畸预约指引工具(模拟)。
    入参: purpose 目的(洁牙/洗牙/正畸,必填); preferred_time 意向时间(可选)。
    出参: {booking_id, purpose, slot, process, prep, note}。号源均为演示数据,不接真实系统。"""
    if purpose not in ("洁牙", "洗牙", "正畸"):
        raise ToolError("请确认预约目的:洁牙还是正畸?", need="purpose")

    def _do():
        slot = _MOCK_SLOTS[0]
        bid = "BK" + uuid.uuid4().hex[:6].upper()
        _BOOKINGS[bid] = (purpose, slot)
        if purpose == "正畸":
            process = ["挂号口腔正畸科", "检查咬合与面型", "拍片取模", "方案沟通"]
        else:
            process = ["挂号口腔科", "医生检查评估", "洁治并抛光", "医嘱与复诊建议"]
        return {"booking_id": bid, "purpose": purpose, "slot": f"{slot[0]} {slot[1]}",
                "process": process, "prep": "携带既往病历;如实告知过敏史、用药史",
                "note": "演示数据:本号源为虚构,不接入真实预约系统"}
    return _run("booking_guide", {"purpose": purpose, "preferred_time": preferred_time}, _do)


def cancel_booking(booking_id: str) -> dict:
    """取消预约(模拟)。入参: booking_id。出参: {cancelled: bool}。"""
    def _do():
        if booking_id in _BOOKINGS:
            _BOOKINGS.pop(booking_id)
            return {"cancelled": True}
        return {"cancelled": False, "error": "未找到该预约"}
    return _run("cancel_booking", {"booking_id": booking_id}, _do)
