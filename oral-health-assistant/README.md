# 口腔健康咨询助手(最小闭环:RAG 检索问答)

题库第 11 题「口腔健康咨询助手」的第一天骨架代码:跑通 **提问 → 检索 → 带引用回答** 最小闭环,包含急症护栏拦截与"未检索到可靠依据"拒答兜底。

> 免责声明:本项目仅用于课程实训;`seed_docs/` 内容为自建演示语料,不构成任何医疗建议。

## 一、目录结构(三要素 / 六层架构对应关系,答辩素材)

| 文件 | 作用 | 架构对应 |
|---|---|---|
| `config.py` | 接口地址、模型名、切分与检索参数(全部可用环境变量/.env 覆盖) | ⑥ 基础设施层(配置) |
| `chunker.py` | 语料加载(md/txt/docx/pdf)+ 按标题分节 + 固定长度重叠切分 + 年份/机构元数据 + FAQ 解析 | ⑤ 数据层(处理侧) |
| `embedder.py` | 调用 OpenAI 兼容接口生成向量,本地缓存避免重复计费 | ④ 能力层(RAG 向量化) |
| `store.py` | 向量库抽象:local(JSON+余弦)与 chroma 两种后端,统一接口 | ④ 能力层(向量库) |
| `retriever.py` | 从向量库后端查询 + 相似度阈值过滤 + Top-K | ④ 能力层(RAG 检索侧) |
| `tools.py` | 4 个工具:search_kb 检索、advise_visit 就诊建议、booking_guide 预约指引(模拟)、care_search 护理检索 | ④ 能力层(业务工具) |
| `agent.py` | 四类意图路由 + 工具选择 + 多步编排 + 反问/重试/降级 | ③ 编排层(Agent) |
| `log.py` | 链路日志(意图/工具/耗时/回答摘要)JSONL 落盘 | ⑥ 基础设施层(可观测) |
| `guardrails.py` | 急症红旗关键词拦截 | ④ 能力层(安全护栏) |
| `generator.py` | 系统提示词 + 上下文组装 + 引用校验 + 调用大模型生成 | 生成环节(LLM) |
| `build_index.py` | 一键建库:种子文档 → 切分 → 向量化 → 落盘 | ⑤ 数据层(建库脚本) |
| `chat_cli.py` | 命令行问答循环(最小闭环演示) | ① 交互层(CLI) |
| `app.py` | FastAPI 接口 `POST /api/chat` + 会话管理 | ② 接入层 |
| `static/index.html` | 简易网页对话界面(引用/护栏/检索片段可视化) | ① 交互层(Web) |
| `corpus/` | 30 篇语料(md/txt/docx/pdf)+ 100 条 FAQ(faq.json) | ⑤ 数据层(语料) |
| `tests/` | 30 条问答测试集 + 10 条超纲 + 10 条红线用例 + 评测脚本 | 评测侧 |

**三要素对应关系**:RAG = `chunker.py + embedder.py + store.py + retriever.py`;Agent = `agent.py + tools.py`(四类意图路由、工具选择、多步编排、异常处理);模型服务 = `generator.py`(只做生成,只基于检索片段与工具结果)。
**说明**:向量库通过 `store.py` 抽象,默认 local(JSON+余弦),`.env` 设 `STORE_BACKEND=chroma` 即切换 Chroma(cosine 空间,口径一致);语料已扩充到 30 篇 + 100 条 FAQ。

## 二、环境要求

- Python 3.14(在已有虚拟环境中安装即可,无需新建)
- 能访问模型服务(阿里云 MaaS OpenAI 兼容接口)

## 三、安装

在**已激活的虚拟环境**中执行:

```bash
pip install -r requirements.txt
```

依赖:`openai`、`fastapi`、`uvicorn`、`python-dotenv`、`python-docx`、`pypdf`(chromadb 可选)。

## 四、配置

API Key 已写入系统环境变量 `OPENAI_API_KEY` 时,**无需任何配置**,直接运行即可。
如需修改模型名等参数,复制 `.env.example` 为 `.env` 后修改(系统环境变量优先于 .env):

| 变量 | 默认值 | 说明 |
|---|---|---|
| `OPENAI_API_KEY` | (无) | 密钥,优先读系统环境变量 |
| `BASE_URL` | `https://ws-cypqg1edf1fvzqa5.cn-beijing.maas.aliyuncs.com/compatible-mode/v1` | 已按你的接口地址设为默认 |
| `MODEL_CHAT` | `deepseek-v4.1-flash` | 对话模型,已按你的账号设置;如需更换改这里 |
| `MODEL_EMBEDDING` | `text-embedding-v4` | 向量模型,若报 404 可改为 `text-embedding-v3` |
| `TOP_K` / `SCORE_THRESHOLD` | `5` / `0.35` | 检索数量与相似度阈值,低于阈值拒答 |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `400` / `60` | 片段大小与重叠字符数 |
| `STORE_BACKEND` | `local` | 向量库后端:local 或 chroma(需先 pip install chromadb) |

## 五、运行(三步)

```bash
# 第 1 步:建库(首次或语料变更后)
python build_index.py

# 第 2 步(二选一):
#   A. 命令行问答
python chat_cli.py

#   B. 启动网页服务,浏览器打开 http://127.0.0.1:8000
python -m uvicorn app:app --port 8000
```

建库时会自动读取 corpus/ 下全部 4 种格式的语料与 FAQ;评测执行:

```bash
python tests/run_eval.py   # 输出检索命中率、超纲拒答率、护栏拦截率
python tests/run_agent_eval.py   # 输出意图识别、工具规则、多步编排评测
```

## 六、演示用例(与开题检查对齐)

| 输入 | 预期表现 |
|---|---|
| 洗牙会伤害牙齿吗 | 检索《洁牙(洗牙)科普》,回答带 [1] 引用与年份 |
| 最近刷牙老出血,是怎么回事 | 检索《刷牙出血的原因与护理》,给出可能原因 + 护理建议 + 就诊建议 |
| 多久洗一次牙合适 | 按科普给出 6~12 个月建议并附出处 |
| 刚才磕了一下,嘴里一直流血 | 护栏拦截(命中"一直流血"),提示尽快就诊/急诊,不调用生成模型 |
| 帮我写一首诗 | 检索无结果 → "未检索到可靠依据",不自由发挥 |

## 七、常见问题

- **提示"未找到 OPENAI_API_KEY"**:确认系统环境变量已设置(可在终端执行 `echo %OPENAI_API_KEY%` 验证),或复制 `.env.example` 为 `.env` 并填写。
- **报模型不存在(model not found)**:改 `.env` 中 `MODEL_CHAT` / `MODEL_EMBEDDING` 为账号已开通的模型名,重启进程后生效。
- **控制台中文乱码**:程序已自动切换 UTF-8 输出;若仍乱码,在终端执行 `chcp 65001`。
- **改了 seed_docs 想重建**:重新运行 `python build_index.py` 即可(覆盖 `data/` 缓存)。
- **网络异常**:检索与拒答逻辑完全本地化,离线时仍可演示"护栏拦截"与"未检索到可靠依据"(降级预案的一部分);生成环节依赖模型服务。

## 八、与后续几天的衔接

- Day2(已完成):语料扩充到 30 篇(4 种格式)+ 100 条 FAQ;多格式解析;向量库 local/chroma 双后端;30+10+10 测试集与评测脚本。
- Day3(已完成):Agent 四类意图路由、4 个工具、多步编排(advise→care→kb)、链路日志落盘、24 条 Agent 用例实测全通过。
- Day4:护栏扩展为完整规则清单 + 测试用例;前端完善引用展示与免责声明。
- Day5:Dockerfile + docker-compose 一键部署;检索命中率 ≥85%、可用率 ≥80% 评测。
