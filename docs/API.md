# HTTP 接口

服务地址为 http://127.0.0.1:8765 。本机 /docs 提供交互文档，[OpenAPI 快照](openapi.json)可导入客户端。修改路由后运行 python scripts/openapi.py 刷新快照。除 /health、OpenAPI 与静态资源外，业务路径统一以 /api/v1 开头，必须使用 Authorization 请求头，值为 Bearer 加空格和 APP_SECRET。不要将令牌放入 URL。JSON 错误体包含 code、message、request_id，响应头也有 X-Request-ID。接口日期未写偏移时表示 UTC。检索窗口左闭右开，发布时间未知只进入无时间筛选的列表。

|方法与路径|输入及行为|
|---|---|
|GET /topics、POST /topics|个人主题列表或创建。name 必填。goal、keywords、exclude_words、source_ids、timezone、schedule、frequency、enabled 可选。频率为 daily、hourly 或 manual，时间为 HH:mm。关键词任一命中，排除优先。|
|PATCH、DELETE /topics/{id}|按字段修改或软删除。进行中先取消。保留来源和历史记录，移除主题后不再对该主题提供查询。|
|GET、POST /sources|新增需 name、kind、target。github 使用 owner/repo，arxiv 使用检索式，rss 和 url 使用公开地址。|
|POST /sources/{id}/check|连接检查，返回 health、checked_at。HTTP 请求成功与来源健康是两个状态。|
|POST /topics/{id}/runs|手动采集并生成近 7 天报告，暂停状态也可手动操作。|
|POST /agent/news|直接请求热点速览，days 默认 7，上限 90，top_k 默认 6，上限 10。可传 query，支持“今天”“近 3 天”等窗口。返回 run_id，沿用报告和导出接口。|
|POST /agent/runs|query 必填，topic_id 默认为 all，检索全部可见主题。具体主题 ID 限定单主题。intent 默认为 auto，全部主题或 AI 热点主题会识别热点意图，topic 强制常规问答。普通任务 days 默认 7，top_k 默认 8，可传同主题 report_id 作为追问背景。仅注入关联标题，不继承旧引用。|
|GET /runs、GET /runs/{id}|最近 30 个任务或单个任务，包含状态、进度、重试次数、错误类型和 report_id。|
|GET /runs/{id}/events|每秒 SSE 状态，终态后关闭。浏览器用带 Bearer 的 fetch 读流，也可每 2 秒轮询。|
|POST /runs/{id}/cancel、POST /runs/{id}/retry|协作取消或创建新的重试任务。已保存的采集记录保留。|
|GET /items|topic_id、source_id、min_score、today、days、favorite、ignored、offset、limit。默认排除忽略项，每页 20，最多 100。|
|GET /items/{id}|来源、相关页面、评分因子、版本、片段及反馈。|
|POST /items/{id}/feedback|action 为 favorite、ignore 或 clear，可传 reason。忽略后从默认列表和检索范围移除。|
|POST /retrieval|同提问参数，topic_id 缺省或 all 表示全部可见主题，直接返回当前可用索引下的证据。未运行索引的条目无结果。|
|GET /reports、GET /reports/{id}|可按 topic_id 过滤，offset 每页 50。详情含 Markdown、结构化声明、证据和模型使用量。|
|GET /reports/{id}/export|下载同一份 UTF-8 Markdown。|
|GET、PATCH /settings|状态查询，仅 allow_ai 可修改。密钥和服务地址不回传；返回 `deepseek_configured`、`news_summary_opt_in`、`news_summary_active` 和模型名状态。DeepSeek 摘要配置默认关闭，详见 README。|

提交任务返回 202 和 run_id。同主题并发返回 409。queued 等待领取，running 执行中，succeeded、partial、cancelled、failed 为终态。partial 也可能有完整的来源摘录。外部搜索没有授权适配器，不向模型注册。

热点报告详情的 `structured_content.collection` 记录本次成功与总来源数、真正新入库的条目数、已更新条目数和最近成功时间。每个 `sources` 记录对应一次尝试，`matched=null` 表示抓取失败，`matched=0` 表示成功抓取但窗口内无条目。`last_success_at` 在失败时仍保留最后一次成功时间。`events[].summary_facts` 保存 `text`、`evidence_id` 与逐字 `quote`，引用链接取自同一份报告的 `evidence`。历史报告可能没有这些字段。

## 本机 PowerShell 调用

在项目根目录执行。示例不显示令牌，运行前先通过界面采集一个主题。

~~~powershell
$token = (Get-Content .env | Where-Object { $_.StartsWith('APP_SECRET=') }).Substring(11)
$headers = @{Authorization = "Bearer $token"}
$api = 'http://127.0.0.1:8765/api/v1'
$topics = Invoke-RestMethod "$api/topics" -Headers $headers
$body = @{topic_id=$topics[0].id; query='最近一周有哪些版本更新？'; days=7; top_k=5} | ConvertTo-Json
$result = Invoke-RestMethod "$api/agent/runs" -Headers $headers -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
Invoke-RestMethod "$api/runs/$($result.run_id)" -Headers $headers
~~~
