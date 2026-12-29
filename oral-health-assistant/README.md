# 口腔健康咨询助手(Day1 骨架:最小闭环)

题库第 11 题「口腔健康咨询助手」的第一天骨架代码:跑通 **提问 → 检索 → 带引用回答** 最小闭环,包含急症护栏拦截与"未检索到可靠依据"拒答兜底。

> 免责声明:本项目仅用于课程实训;`seed_docs/` 内容为自建演示语料,不构成任何医疗建议。

## 一、目录结构(三要素 / 六层架构对应关系,答辩素材)

| 文件 | 作用 | 架构对应 |
|---|---|---|
| `config.py` | 接口地址、模型名、切分与检索参数(全部可用环境变量/.env 覆盖) | ⑥ 基础设施层(配置) |
| `chunker.py` | 语料加载 + 按标题分节 + 固定长度重叠切分 + 年份元数据 | ⑤ 数据层(处理侧) |
| `embedder.py` | 调用 OpenAI 兼容接口生成向量,本地缓存避免重复计费 | ④ 能力层(RAG 向量化) |
| `retriever.py` | 余弦相似度 + 相似度阈值 + Top-K 检索 | ④ 能力层(RAG 检索侧) |
| `guardrails.py` | 急症红旗关键词拦截 | ④ 能力层(安全护栏) |
| `generator.py` | 系统提示词 + 上下文组装 + 引用校验 + 调用大模型生成 | 生成环节(LLM) |
| `build_index.py` | 一键建库:种子文档 → 切分 → 向量化 → 落盘 | ⑤ 数据层(建库脚本) |
| `chat_cli.py` | 命令行问答循环(最小闭环演示) | ① 交互层(CLI) |
| `app.py` | FastAPI 接口 `POST /api/chat` + 会话管理 | ② 接入层 |
| `static/index.html` | 简易网页对话界面(引用/护栏/检索片段可视化) | ① 交互层(Web) |
| `seed_docs/` | 5 篇自建演示语料(md,带发布年份) | ⑤ 数据层(语料) |

**三要素对应关系**:RAG = `chunker.py + embedder.py + retriever.py`;模型服务 = `generator.py`(只做生成,只基于检索片段);Agent 编排(意图路由、工具选择)将在第 3 天加入,Day1 暂为"护栏 → 检索 → 生成"直连链路。
**说明**:向量目前存本地 JSON + 纯 Python 余弦检索,Day2 将替换为 Chroma 向量库并把语料扩充到 ≥30 篇 + 100 条 FAQ(接口已隔离在 `embedder.py` / `retriever.py`,替换不影响其他模块)。

## 二、环境要求

- Python 3.14(在已有虚拟环境中安装即可,无需新建)
- 能访问模型服务(阿里云 MaaS OpenAI 兼容接口)

## 三、安装

在**已激活的虚拟环境**中执行:

```bash
pip install -r requirements.txt
```

依赖仅 4 个:`openai`、`fastapi`、`uvicorn`、`python-dotenv`。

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

- Day2:向量库替换为 Chroma;语料扩充到 ≥30 篇 + 100 条 FAQ;切分参数评测记录。
- Day3:加入 Agent 意图路由与业务工具(症状与就诊建议、洁牙/正畸预约指引(模拟)、护理要点检索)。
- Day4:护栏扩展为完整规则清单 + 测试用例;前端完善引用展示与免责声明。
- Day5:Dockerfile + docker-compose 一键部署;检索命中率 ≥85%、可用率 ≥80% 评测。
