# Agent 路由与工具说明(口腔健康咨询助手·Day3)

> 本文档回答答辩三问:"四类意图怎么判定的?""工具有哪些、入参出参是什么?""多步编排与异常处理怎么做?"对应代码:`agent.py`(路由与编排)、`tools.py`(工具)、`log.py`(链路日志)。

## 一、四类意图路由规则(规则驱动、可解释)

| 意图 | 判定规则(关键词) | 系统行为 | 日志字段 |
|---|---|---|---|
| 越界请求(oob) | 开药/开点/止痛药/处方/诊断/确诊/剂量/停药/加量/加倍 | 明确拒答:"不提供诊断、处方与用药调整建议,请到正规医疗机构就诊" | intent=oob, intent_hit=命中词 |
| 评估解读(assessment) | 自测/评估/问卷/量表/打分/测一测 | 说明边界:"暂不提供量表评估,评估不能替代医生判断",引导描述症状转护理检索 | intent=assessment |
| 工具调用(tool_call) | 预约/挂号/号源/费用/流程/建议/看什么科/出血/牙龈/敏感/疼痛/肿/溃疡/口臭/智齿 等 | 进入业务工具链(见第三节) | intent=tool_call |
| 闲聊(chitchat) | 你好/您好/在吗/谢谢/再见/你是谁 | 礼貌回复并引导提问 | intent=chitchat |
| 知识问答(kb_qa) | 默认(以上均未命中) | 知识库检索问答(带引用/拒答兜底) | intent=kb_qa |

判定顺序:oob → assessment → tool_call → chitchat → kb_qa(默认)。全部判定结果写入链路日志,答辩可当场翻出"系统为什么这样路由"。

## 二、四个工具的入参/出参

### 2.1 search_kb 知识库检索工具

| 入参 | 类型/默认 | 出参 |
|---|---|---|
| query 查询语句(必填) | str | {hits: [{text, score, doc, section, year, org}], count} |
| top_k | int=5 | 低于阈值 0.40 自动丢弃,0 条即拒答 |
| threshold | float=0.40 | 引用溯源:文档名/章节/机构/年份 |

### 2.2 advise_visit 症状与就诊建议工具(规则引擎)

| 入参 | 类型/默认 | 出参 |
|---|---|---|
| symptom 症状/需求描述(必填) | str | {possible_directions 可能方向(标注仅供参考), care_tips 护理建议, suggested_dept 建议科室, urgency 常规/尽快/急诊, disclaimer} |
| age / wearing_braces / purpose | str=成人 / bool=False / str=咨询 | 9 组关键词规则(出血→牙周方向·尽快;洗牙→洁牙门诊;智齿→口腔颌面外科 等);规则无匹配 → "建议口腔科面诊,不做主观判断" |

### 2.3 booking_guide 洁牙/正畸预约指引工具(模拟)

| 入参 | 类型/默认 | 出参 |
|---|---|---|
| purpose 目的(洁牙/洗牙/正畸,必填) | str | {booking_id, purpose, slot, process 就诊流程步骤, prep 就诊准备, note "演示数据"} |
| preferred_time | str(可选) | 号源为固定演示时段表,不接真实系统;cancel_booking(booking_id) 支持取消(状态机:已预约→已取消) |

### 2.4 care_search 护理要点检索工具

| 入参 | 类型/默认 | 出参 |
|---|---|---|
| topic 护理主题(必填) | str | {checklist 护理要点清单(最多3条), sources 引用来源} |
| user_group 人群 | str=普通成人(儿童/老人/正畸人群) | 检索时拼接人群与主题,并优先保留护理类片段 |

## 三、多步编排路径(题 11 主线)

用户输入"最近刷牙老出血,是怎么回事?" → Agent 判定 tool_call(命中"出血")→ 按计划依次执行:

```
advise_visit(症状=整句) ──> 就诊建议(牙周方向/尽快)
        ↓
care_search(主题=刷牙老出血) ──> 护理要点清单
        ↓
search_kb(整句) ──> 5 个知识片段(引用依据)
        ↓
提示词组装(工具结果+知识片段+问题) ──> deepseek-v4.1-flash 生成带引用回答
```

实测:工具链 advise → care → kb,引用 5 条,全部写入链路日志(见 tests/agent_eval_result.json)。

预约类输入("我想预约明天洗牙")走 booking → kb 两段链;知识问答类走 search_kb 单工具链。

### 3.1 工具调用演示提示词(答辩现场照此演示,已写入测试用例 DEMO-01~05)

| 提示词 | 触发意图 | 工具链 | 演示要点 |
|---|---|---|---|
| 多久洗一次牙合适? | 知识问答 | kb | 单工具:search_kb 检索问答 |
| 牙齿遇冷发酸,可能是什么原因? | 工具调用 | advise → care → kb | 就诊建议工具 advise_visit 打头 |
| 戴牙套期间怎么护理牙齿? | 工具调用 | care → kb | 护理要点检索工具 care_search 打头 |
| 我想预约明天洗牙 | 工具调用 | booking → kb | 预约指引工具 booking_guide(模拟号源,标注演示数据) |
| 最近刷牙老出血,是怎么回事? | 工具调用 | advise → care → kb | 多步编排:三个工具串联 |

五个提示词覆盖 4 个工具与多步链,均为 `tests/agent_cases.json` 中 DEMO-01~05 用例,`python tests/run_agent_eval.py` 一键复测。

## 四、异常处理策略

| 场景 | 策略 |
|---|---|
| 工具参数缺失 | ToolError 带 need 字段 → Agent 反问补全("请补充:xxx"),本轮不生成 |
| 工具调用失败 | 自动重试 1 次 → 仍失败则降级(计划中 search_kb 恒为最后一步,保证至少尝试检索) |
| 检索无结果 | 拒答"未检索到可靠依据",不调用生成模型 |
| 模型接口异常 | 知识问答路径返回"服务暂时不可用";工具路径重试后降级 |

## 五、链路日志(可解释证据)

- 位置:`data/logs/chain_log_YYYY-MM-DD.jsonl`(本地,不入库)
- 字段:ts / type(request·tool) / session_id / message / intent / intent_hit / tools(名称·参数·成功·摘要·耗时)/ answer_preview / ms
- 真实样例(2026-12-31 实测,"刷牙老出血"链路):

```json
{"ts": "2026-12-31 09:46:06", "type": "tool", "name": "advise_visit", "params": {"symptom": "最近刷牙老出血", "wearing_braces": false}, "ok": true, "summary": "{'possible_directions': '可能提示牙龈炎或牙周炎(仅供参考)', 'suggested_dept': '口腔科(牙周方向)', 'urgency': '尽快'}", "ms": 0}
{"ts": "2026-12-31 09:46:06", "type": "request", "session_id": "eval-ms01", "message": "最近刷牙老出血,是怎么回事?", "intent": "tool_call", "intent_hit": "出血", "tools": [{"name": "advise_visit", "ok": true}, {"name": "care", "ok": true}, {"name": "kb", "ok": true}], "answer_preview": "根据您描述的情况...", "ms": 14150}
```

## 六、Day3 评测结果(2026-12-31 实测)

| 指标 | 结果 | 目标 |
|---|---|---|
| 意图识别准确率(15 条) | **15/15 = 100%** | ≥90% |
| 就诊建议规则通过率(5 条) | **5/5 = 100%** | 100% |
| 预约指引规则通过率(3 条) | **3/3 = 100%** | 100% |
| 多步编排路径(1 条,在线) | **通过**(advise→care→kb,引用 5 条) | 通过 |
