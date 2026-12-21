# 部署、备份与恢复

## Linux 和 Windows

开发主机使用 Windows Docker Desktop 的 Linux 容器，Linux 服务器使用 Docker Engine 和 Docker Compose 插件。建议使用支持 start_interval 的 Compose 版本。先准备 .env，启动入口为项目根目录。

```sh
python scripts/init_env.py
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
docker compose ps
docker compose exec backend alembic current
docker compose exec backend alembic check
docker compose exec nginx nginx -t
```

只在生成新配置时运行初始化脚本。后端容器启动命令按顺序运行 alembic upgrade head、python -m app.setup 和 Uvicorn。手动补跑迁移可执行 `docker compose exec backend alembic upgrade head`。PostgreSQL 镜像带 pgvector，首次初始化的数据库角色有创建扩展权限。已有数据卷先备份再升级。

默认仅 Nginx 在本机回环地址发布两个入口，8100 提供 Web 员工后台，8102 提供 App 网关和前端预览。数据库、Redis 和 FastAPI 均无宿主机映射。PORT 只调整后台端口，APP_PORT 和 BIND_HOST 控制 App 的端口和地址。

部署时应分别配置 App 与管理后台的 HTTPS 域名，只对授权人员提供管理入口。将各自的完整来源写入 APP_ORIGINS、ADMIN_ORIGINS，多个来源用英文逗号分隔，启用 SECURE_COOKIE=true。ALLOWED_ORIGINS 兼容旧配置，仅为 App 增加额外的非管理来源。外层代理不要记录查询中的用户信息，需正确传递来源地址并关闭 SSE 缓冲和缓存。不要公开数据库、Redis、Worker 和 API 端口。生产前设置网络隔离、资源限额、日志保留和数据库最小权限角色。不要初始化开发或演示账号。

## 员工账号

开发环境可使用 `python scripts/init_console.py`。初始化脚本只在本地写入随机凭据。重建空库后若本地凭据文件仍然存在，需要核对实际账号，使用下面的命令单独创建。正式部署在受信任的服务器终端逐个创建员工，命令会交互读取 14 至 128 位密码。

```sh
docker compose exec backend python -m app.staff create --role admin --name 管理员 --email admin@example.org
docker compose exec backend python -m app.staff create --role operator --name 运营 --email ops@example.org
docker compose exec backend python -m app.staff disable --email ops@example.org
docker compose exec backend python -m app.staff reset --email ops@example.org
```

停用或重置会撤销该员工的现有会话。reset 重置密码并启用账号，create 不会覆盖已有账号。后台不提供自注册、代登录或修改用户个人数据的接口。管理员负责[发布 App 内容](content.md)，运营只读。不要将开发密码文件、签名密钥、浏览器登录数据和用户截图放进源码包。

## 内容升级

先备份 PostgreSQL，再部署服务。后端启动时升级到 Alembic 0004，写入首批动作、模板及其他发布内容。核对当前版本可运行 `docker compose exec -T backend alembic current`。已有部署更新 Nginx 配置后执行 `docker compose exec -T nginx nginx -t` 和 `docker compose exec -T nginx nginx -s reload`。后台上传入口需要允许 2 MB 请求，其他业务请求仍限制在 128 KB。

内容、版本和上传图片均在数据库中，需一并备份。服务重启不会重置编辑结果。首次升级前的 APK 需要更新，后续编辑走 API。演示后台用另一个数据库，不能在主环境修改演示内容。

## 排障

- /health 检查数据库连接。Redis 和 PostgreSQL 有独立健康探针。Beat 检查进程，Worker 检查目标节点 ping，前端和入口检查 HTTP。
- 业务状态以 PostgreSQL 为准。Redis 开启 AOF。pending 超过一分钟会被重新投递，同一运行由条件更新认领。Worker 默认软超时 840 秒，硬超时 900 秒。
- 排查时按 request_id、workflow_id 或 agent_run_id 关联日志。不要复制含凭据的完整环境配置。模型错误不会原样回传上游响应体。

## PostgreSQL 备份

以下命令在 PowerShell 或 Linux 终端均可执行。用容器内文件避免旧版 PowerShell 重定向二进制输出的问题。生产备份需存至受限的加密目录，避免覆盖上一次归档。

```sh
docker compose exec -T postgres pg_dump -U day -d day100 -Fc -f /tmp/day100.dump
docker compose cp postgres:/tmp/day100.dump ./day100.dump
docker compose exec -T postgres pg_restore -l /tmp/day100.dump
```

备份包含用户数据、Token 摘要和工作流检查点。Redis AOF 用于快速恢复队列，不能代替 PostgreSQL 备份。

## 先在新库演练恢复

```sh
docker compose cp ./day100.dump postgres:/tmp/restore.dump
docker compose exec -T postgres createdb -U day day100_restore
docker compose exec -T postgres pg_restore -U day --no-owner --exit-on-error -d day100_restore /tmp/restore.dump
docker compose exec -T postgres psql -U day -d day100_restore -c "SELECT count(*) FROM plans"
```

演练使用新数据库名，保留原库。切换生产数据前先停止入口和写入进程，核对版本、检查点、账号和任务数量，确认目标 Redis 队列不会混用旧任务。在部署副本中将 DATABASE_URL 指向验收完成的新库并执行迁移。保留旧库与原始归档作为回滚路径。

## 手机库的可选临时公网入口

电脑需保持唤醒，Docker Desktop、day100-phone 和需要的本地模型需在运行。在项目根目录的 PowerShell 执行以下命令。只在希望开放公网时使用 Start。

```powershell
.\scripts\public_app.ps1 -Action Start
.\scripts\public_app.ps1 -Action Status
.\scripts\public_app.ps1 -Action Stop
```

Start 连接已有手机库与 Worker，创建专用的 HTTPS 来源配置、接口进程和网关。不会建库、运行迁移、注入演示账号或改动防火墙。链接在 .local/public-entry/url.txt，二维码在 .local/public-entry/iphone.png。Status 检查当前入口。Stop 结束临时隧道及公网网关，保留本地两个实例。重开隧道后使用新链接并替换旧二维码和主屏幕图标。当前公网接口复用本地手机后端镜像，升级该实例镜像后需重新执行 Start。

这个入口适用于短期测试。知道网址的访客可以打开页面、自行注册和占用本机推理资源。只向可信测试者分发，使用独立密码，避免上传敏感资料。流量经 Cloudflare 转发。App 与手机局域网入口共享账号、数据和 AI 用量，但不同域名需分别登录。管理员仍在本机 8103 操作。本机查看公网 API 日志可用 `docker logs --tail 80 day100-public-public-api-1`，Worker 日志仍按手机实例查。

[Cloudflare Quick Tunnels 限制](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)包括无可用性保证、主机名随隧道更新和不支持 SSE。公网网关仅对事件接口返回 204，触发 App 既有的状态查询回退。不会重新 POST 问题。局域网端保留 SSE。公网网关禁用访问日志、限制注册频率、拦截后台路径，个人 API 由应用鉴权。持久在线需要另外配置固定域名和可靠主机。
