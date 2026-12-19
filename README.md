# AI Radar · 个人情报工作台

把分散在 RSS、GitHub 和新闻网站上的更新整理成一份可以逐条核对的中文报告。打开一条结论，就能查看原文链接、发布时间和引用片段。

**FastAPI · Vue 3 · TypeScript · LangGraph · SQLite / PostgreSQL · ONNX Runtime**

## 从一个问题开始

想知道过去一周有哪些 AI 模型发布？选择“全部主题”，点击“近 7 天 AI 热点”。工作台会刷新公开来源、合并重复报道，并保留每条消息的出处。如果部分来源失败，页面会列出采集明细。

- **追踪主题**　按关键词和来源采集，保存文章版本，支持手动运行与定时任务。
- **检索与报告**　按主题或跨主题检索，通过原文片段复核结论，支持 Markdown 导出。
- **按需翻译**　在文章或报告证据旁点击翻译，保留原文供对照。翻译与模型摘要需单独配置外部模型。

新安装默认关闭外部模型。首次使用请先完成下方安装，之后可运行 Windows 启动脚本 `start.cmd`。

## 从干净目录安装

已实测 Windows、Python 3.13.1、Node 24 和 pnpm 11.25。建议使用 Python 3.13 以匹配本次锁定的依赖。以下为 PowerShell，使用前确认 python 指向 3.13。

~~~powershell
python -m venv .venv
$env:PYTHONPATH = 'backend'
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe scripts/init.py
.\.venv\Scripts\python.exe scripts/model.py
.\.venv\Scripts\python.exe -m alembic upgrade head
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend build
.\start.cmd
~~~

Linux / macOS 将解释器换为 .venv/bin/python，设置 export PYTHONPATH=backend，在根目录执行相同步骤，最后用 .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8765。开发热更新用 pnpm --dir frontend dev，Vite 将 /api 代理到 8765。不要使用多进程运行本地队列。

## 工作台使用

打开 [本机工作台](http://127.0.0.1:8765)，在项目根目录的 .env 查找 APP_SECRET，只复制等号右侧作为登录令牌。不要发到聊天中。令牌只存于当前标签页的 sessionStorage。停止服务用 Ctrl+C。若端口已占用，先确认原服务是否仍在运行。

1. 打开“追踪主题”。示例主题初始暂停，支持手动运行。关键词留空会接收所有关联来源。新增 URL 后保存所属主题并点击“立即运行”。
2. 在工作台查看各来源增量、索引和工具执行。情报库可以筛选日期、来源、重要度、收藏或忽略。标题打开版本与证据，原文链接单独打开。
3. 工作台默认选择“全部主题”，会检索你的所有可见主题，自动去除同一条情报在多个主题中的重复命中。也可以选定一个主题缩小范围。直接问“最近有哪些 AI 热点？”，或者点“近 7 天 AI 热点”，即可刷新公开资讯。在“报告中心”打开报告、查证引用或继续追问。发布时间缺失的条目可浏览，不进入有时间限制的报告。
4. 在设置中检查来源、模型及任务状态。确有持续采集需求时再开启主题调度。主题暂停只停止自动执行。计划默认每天 08:00，使用主题的 IANA 时区。

## AI 热点速览

在“全部主题”下询问近期 AI 热点时，系统会按需创建或补齐“AI 热点”主题的公开来源：量子位、IT之家、Google DeepMind、Google Research、MIT News、TechCrunch、The Verge、Hugging Face、OpenAI，以及 Hacker News 讨论。新增文章遵守项目的 robots 检查和公网地址限制。报告按相同原文链接或高度相似标题聚合事件。中英文标题只有在具体模型/版本名完全一致、动作类别一致且发布时间相差不超过 48 小时时才合并，并展示聚合依据；向量相似度不会单独触发合并。每个事件保留各来源的原文链接、日期和摘录。热度参考分有可展开的分项和权重：有 Hacker News 讨论时按互动 45%、资讯来源覆盖 35%、72 小时指数衰减新鲜度 20% 计分；没有讨论时按来源覆盖 64%、新鲜度 36% 计分。资讯来源覆盖不等于独立事实核实。该分数只用于站内排序，不代表全网热度或事实真实性。部分来源失败时保留可用记录和失败提示，无证据时明确告知。

配置后可用 DeepSeek 作为 Agent 主模型与热点中文摘要模型。主模型请求包含用户问题、主题、检索到的证据片段和必要工具结果；热点摘要请求只包含应用维护的公开来源标题、来源名、发布时间和截短摘录，不发送用户提问或用户自建来源。两类请求都会产生 token 用量。主模型使用 OpenAI 兼容 Chat Completions，工具调用时关闭思考模式，以适配强制函数调用；默认模型 `deepseek-flash` 及接口格式参照[官方接口文档](https://api-docs.deepseek.com/api/create-chat-completion/)。价格随实际 token 用量变化，详见[官方价格页](https://api-docs.deepseek.com/quick_start/pricing/)。模板 `.env.example` 仍默认关闭。若要停用摘要，将 `NEWS_SUMMARY_ENABLED` 设为 `false`；若要停用所有对话模型，将 `LLM_ENABLED` 设为 `false`。设置页显示服务和摘要状态。

|环境变量|用途|默认值|
|---|---|---|
|`DEEPSEEK_API_KEY`|服务端 DeepSeek API 密钥|空|
|`DEEPSEEK_BASE_URL`|OpenAI 兼容 API 地址|`https://api.deepseek.com`|
|`DEEPSEEK_MODEL`|摘要模型|`deepseek-flash`|
|`DEEPSEEK_TIMEOUT_SECONDS`|单次摘要请求超时秒数|`20`|
|`NEWS_SUMMARY_ENABLED`|显式开启 DeepSeek 摘要请求|`false`|
|`LLM_ENABLED`|启用 LangGraph Agent 对话模型|`false`|
|`LLM_BASE_URL`|Agent 的 OpenAI 兼容端点|`https://api.deepseek.com`|
|`LLM_MODEL`|Agent 模型|`deepseek-flash`|

热点速览使用可复核的统计和原文，不需要大模型密钥。网络查询词固定为 AI，用户原话不会发送给新闻接口。常规跨主题问题仍使用原有向量检索和 Agent，选定单一主题时遵守该范围。暂停采集的主题保留历史结果。系统不自动为所有主题抓取新内容。

报告顶部显示本次成功来源数、新入库条数与最近成功采集时间。展开采集明细可区分「成功但窗口内无条目」和「刷新失败」。每条 DeepSeek 中文摘要事实都可展开查看对应的原文片段或打开原网页，Markdown 导出使用同一引用。后端检查证据编号、逐字引文、数字与英文术语；原文是否支持完整中文表述仍可逐条人工复核。

## 模型与数据边界

- 初始化脚本只在没有 .env 时创建随机 APP_SECRET 和数据库密码。旧 .env 不会被覆盖。谨慎保管 .env、data、备份和输出文件。不要提交任何真实凭据。
- 默认本地向量模型是 [Xenova/multilingual-e5-small](https://huggingface.co/Xenova/multilingual-e5-small)，384 维。scripts/model.py 校验 tokenizer.json 与量化 ONNX 的 SHA-256。主站不可达可用 --mirror 选择 hf-mirror.com。未准备权重时显示 text-only，按重要度排序。模型变更后运行 python scripts/index_all.py 生成新索引，历史引用保留。
- 可选用 DeepSeek。`LLM_API_KEY` 留空时，只有当 `LLM_BASE_URL` 是 `https://api.deepseek.com`，服务才会复用 `DEEPSEEK_API_KEY`，密钥不会写入源码。`.env.example` 默认关闭模型，按需配置并重启。使用 DeepSeek 时，用户问题、主题、检索证据与必要工具结果会发送到 DeepSeek。
- 外部向量服务独立开关 ALLOW_REMOTE_EMBEDDING，默认关闭。若主动启用，填写 EMBEDDING_BASE_URL、EMBEDDING_API_KEY、EMBEDDING_MODEL 与实际 EMBEDDING_DIM。此时索引内容和检索词会发送给指定服务。关闭对话模型不会自动关闭外部向量服务。
- GITHUB_TOKEN 可选，仅用于 GitHub 官方 API。默认匿名读取公开来源。搜索、通知、招聘平台、公开发布和 MCP 均未启用。不要导入含登录凭据、私人令牌或付费墙的地址。

## 架构与可追溯性

|位置|职责|
|---|---|
|backend/app/ingestion|安全 HTTP、robots 检查、标准化、去重、版本和可解释评分。保存标题、来源、日期与最多 2500 字符摘录。|
|backend/app/retrieval|按段落或标点边界切分，E5 使用约 480 tokens 和 80 tokens 重叠。按主题、权限、忽略反馈、时间及索引版本过滤。单机 SQLite 存向量并由 NumPy 计算余弦相似度，Compose 用 PostgreSQL pgvector 精确检索。|
|backend/app/agent|LangGraph 条件分支与持久化检查点。LangChain bind_tools 动态选择归档检索、来源刷新、主题配置、原文或历史对比。默认 3 轮补充、12 次检索工具调用、180 秒预算，节点边界检查，正在执行的网络请求可能延迟结束。|
|backend/app/workers|确定性采集、调度、重启恢复、幂等报告写入。单机数据库轮询，Compose 由 Celery worker 与独立 beat 运行。|
|backend/app/api、models、schemas|FastAPI、个人令牌鉴权、资源归属、SQLAlchemy 与 Pydantic 接口。|
|frontend/src|Vue 3、TypeScript、Element Plus、详情和可点击的报告来源。|

报告事实要求一条事实对应一个已检索证据和逐字摘录。后端核对编号、原文、数据、时间、权限，重新生成来源链接。跨期结论要求同时引用两期。校验失败重写一次，再失败只保留真实来源摘录。引用存在不代表语义必然成立，尤其要人工确认影响判断和单一来源。页面仅暴露工具与状态，不展示模型私有推理。

## 测试与文档

在根目录设置 PYTHONPATH=backend 后使用虚拟环境执行。pytest backend/tests -q 使用独立 SQLite 和受控故障输入。python scripts/evaluate.py 对固定标题集做本地检索对照。pnpm --dir frontend test 运行 Vitest。pnpm --dir frontend e2e 使用无头浏览器和隔离数据库，需要真实 GitHub 网络与 Windows Edge 或 Linux 的 Playwright Chromium。先构建前端。

scripts/probe.py 会将真实公开来源写入当前数据库，只用于初始化后的示例库。`scripts/local_smoke.py --e2e` 是旧版离线 Qwen 联调脚本。常规回归关闭外部模型。不要对含敏感数据的数据库直接运行测试脚本。data 与 .runtime 均被 Git 与 Docker 构建上下文排除。

`python scripts/verify_live_news.py` 在临时数据库验收真实公开来源。加 `--deepseek` 时额外调用已配置的官方 API，检查热点摘要和一次普通工具问答，内容限于公开报道，会计入 API 用量。

- [REST 接口与调用方式](docs/API.md)
- [Docker 部署、恢复与排错](docs/OPERATIONS.md)
