"""生成环节:系统提示词 + 上下文组装 + 引用校验。模型只做表述,不自由发挥。"""
import re

import config

SYSTEM_PROMPT = (
    "你是'口腔健康咨询助手',面向普通居民提供口腔健康科普与就医指引。\n"
    "规则:\n"
    "1. 只能依据用户消息中【知识片段】的内容回答,不得使用片段以外的知识补充医学结论;"
    "引用时在句末用 [编号] 标注,编号必须对应片段编号。\n"
    "2. 片段不足以回答时,必须明确说'未检索到可靠依据',不得猜测或编造。\n"
    "3. 不诊断疾病、不推荐药物、不给出处方;涉及急症(外伤出血、肿胀伴发热、呼吸困难等)"
    "一律建议尽快就诊或急诊。\n"
    "4. 回答结尾附'引用来源'列表(编号、文档名、章节、发布年份)。\n"
    "5. 使用简洁中文,总篇幅控制在 300 字以内。"
)

_CITATION = re.compile(r"\[(\d+)\]")


def build_context(results: list[dict]) -> str:
    """把检索片段拼成带编号的上下文块。"""
    lines = []
    for i, item in enumerate(results, 1):
        lines.append(
            f"[{i}] 文档《{item['doc']}》·章节「{item['section']}」·发布 {item['year']} 年:\n{item['text']}"
        )
    return "\n\n".join(lines)


def build_messages(history: list[dict], question: str, results: list[dict]) -> list[dict]:
    """组装 system + 历史轮次 + 本轮(片段 + 问题)。"""
    context = build_context(results)
    user_content = f"【知识片段】\n{context}\n\n【用户问题】{question}"
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_content})
    return messages


def sanitize_citations(answer: str, count: int) -> str:
    """校验引用编号:超出片段范围的编号替换为 [引用缺失],防止模型编造引用。"""
    def repl(m):
        n = int(m.group(1))
        return f"[{n}]" if 1 <= n <= count else "[引用缺失]"
    return _CITATION.sub(repl, answer)


def answer(client, history: list[dict], question: str, results: list[dict],
           temperature: float = 0.3) -> str:
    """调用大模型生成回答(只基于检索片段)。"""
    messages = build_messages(history, question, results)
    resp = client.chat.completions.create(
        model=config.MODEL_CHAT,
        messages=messages,
        temperature=temperature,
        max_tokens=800,
    )
    text = (resp.choices[0].message.content or "").strip()
    return sanitize_citations(text, len(results))


def citations_text(results: list[dict]) -> str:
    """生成引用来源列表(答辩时可解释的'可解释证据'之一)。"""
    return "\n".join(
        f"[{i}] 《{item['doc']}》·「{item['section']}」·{item.get('org', '')}·发布 {item['year']} 年"
        for i, item in enumerate(results, 1)
    )
