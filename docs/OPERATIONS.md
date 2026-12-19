# 运维、部署与恢复

## 单机版

在项目根目录运行，Python 模块搜索路径设为 backend。使用单进程 Uvicorn 和一个后台线程，每 2 秒扫描数据库。启用定时主题后，服务必须在运行。默认按主题时区每天 08:00 触发。按小时模式取时间里的分钟字段，窗口仍覆盖过去一天。当天错过触发时间会补跑一次，跳过早于创建时间的计划。计划按主题和当地日期或小时构造幂等键。长任务不能重复领取。运行中断超过 12 分钟自动重新排队，尝试 3 次后需手动重试。切换时区或夏令时前应检查任务记录。

## 私有部署

需要 Docker Engine 和 Compose v2。先用 python scripts/init.py 创建 .env，确认 APP_SECRET、POSTGRES_PASSWORD 已设置，密码建议使用脚本生成的 URL 安全字符。准备 data/e5 后运行下列命令。没有本地权重且未配置外部 embedding 时会明确降级。

~~~sh
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose logs --tail 80 migrate api worker beat
~~~

数据库使用 pgvector/pgvector:pg17，Redis 7 开启 AOF。迁移容器执行 Alembic 并初始化个人主题。API、worker 和 beat 共用镜像，worker 处理任务，单实例 beat 每 10 秒投递扫描任务。不要单独扩容 beat。仅映射 127.0.0.1:8765。数据库与 Redis 不对宿主机开放端口。PostgreSQL 和本地 SQLite 数据相互独立，不会自动同步。镜像仅挂载本地 E5 文件，容器内的 127.0.0.1 不指向宿主机推理程序。

这是个人版。公网开放前须获得明确授权，启用 HTTPS、独立身份认证、反向代理请求限额、出站网络隔离和备份。不要把开发服务器直接暴露。生产更新前在副本上验证镜像、迁移与回滚。服务停止用 docker compose down，保留卷。

## 备份恢复

- 单机先停止服务，设置 PYTHONPATH 后执行 python scripts/backup.py。脚本按时间在 data/backups 创建 SQLite 备份并执行完整性检查。恢复前保存当前库的副本，服务关闭后将同一备份中的 radar.db 和存在时的 radar.db.graph 复制到空的数据目录，避免混用 WAL 与旧检查点。恢复匹配版本的 E5 文件，再执行 alembic upgrade head。
- Compose 先停止写入，再用以下命令在数据库容器内导出，避免老版 Windows PowerShell 二进制重定向损坏文件。保留加密的离线副本。恢复演练使用新建的空数据库，禁止直接覆盖生产库。

~~~sh
docker compose stop api worker beat
docker compose exec db pg_dump -U radar -Fc -f /tmp/radar.dump radar
docker compose cp db:/tmp/radar.dump ./data/radar.dump
docker compose start api worker beat
docker compose exec db createdb -U radar radar_restore
docker compose exec db pg_restore --exit-on-error -U radar -d radar_restore /tmp/radar.dump
~~~

核对主题、版本、报告、引用数量并抽查原文。使用全新 Redis 队列恢复，数据库中的 queued 任务会被重新扫描。单独安全备份 .env，备份和检查点包含私人查询、偏好和原始摘录，不上传到公共仓库。

## 排错

|现象|检查|
|---|---|
|401 或 503|检查根目录 .env 的 APP_SECRET 至少 24 字符，重启后重新登录。|
|首页为空|示例主题初始已暂停。选择立即运行，查看来源健康和任务记录。来源的发布时间可能早于今天。|
|来源异常|核对目标格式、robots、DNS、证书、正常的匿名配额和 3 MB 响应限制。等待限流恢复。程序拒绝私网、凭据 URL、非标准端口与不遵守 identity 编码的站点。|
|检索为空|检查主题、匹配词、忽略反馈、发布时间、窗口和索引版本。运行 python scripts/index_all.py。|
|任务卡在 queued|单机检查 QUEUE_MODE=local，Compose 检查 worker、beat、Redis 和数据库。|
|报告为部分完成|核对设置页、模型是否支持多工具及指定工具调用、证据缺口和来源失败。低参数模型可能无法给出符合要求的结构。|
|前端修改未显示|重新构建 frontend，重启 API。开发期用 pnpm dev 和 8765 端口后端。|
|本地模型无法启动|检查 .runtime/cpu、.runtime/qwen.gguf、8188 和 8765 端口及 .runtime/server.log。不要同时启动两套入口。|
