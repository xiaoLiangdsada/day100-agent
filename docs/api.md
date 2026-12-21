# API 使用说明

前缀 `/api/v1`。普通 JSON 返回 code、message、data、requestId 四个字段。成功时 code 为 0，失败时使用对应 HTTP 状态码。未认证为 401，越权查个人资源统一返回 404，版本冲突返回 409，非法输入返回 422，触发限流返回 429。

## 员工 Web 接口

以下路径同样使用 `/api/v1` 前缀，只在 8100 或独立演示的 8103 访问。后台登录写入路径为 `/api/v1/admin` 的 HttpOnly、SameSite=Strict 会话 Cookie。有效期 8 小时，登录信息失效后返回 401，角色不足返回 403。App 用户令牌不能替代员工身份。用户业务数据只读。管理员可维护公共内容。

|方法与路径|可见范围及参数|
|---|---|
|POST /admin/login、/admin/logout|使用 email 和 password 登录，注销撤销服务端会话|
|GET /admin/me|当前员工编号、名称、角色和运行模式|
|GET /admin/overview|days 取 1 至 90，返回聚合趋势、目标分类及运行状态|
|GET /admin/users|q 与 group 筛选。管理员可以查昵称、邮箱或编号，列表遮盖邮箱。运营只可查编号|
|GET /admin/users/{uid}|限管理员，含基本资料、统计和最近目标，访问写入审计|
|GET /admin/goals|按 uid、status 查询目标类型、版本、时长和进度|
|GET /admin/runs|按 uid、status、kind 筛选运行，返回调用数量、用量及起止时间|
|GET /admin/runs/{rid}|只读节点与调用摘要，访问写入审计|
|GET /admin/audit|限管理员，查询员工登录、退出、详情访问及内容变更|

列表支持 page 和 size，默认第 1 页、每页 12 条，最多 50 条。报表中的注册和运行时间按北京时间分日，行动与打卡采用业务日期。聊天内容、个人记忆、打卡说明、提示词和原始运行输出不在报表内。

## 内容管理

六类 kind 为 exercise、routine、article、direction、prompt、banner。所有查询需要员工会话，写操作要求管理员。字段约束见 [content_types.py](../backend/app/content_types.py)，发布流程见[内容指南](content.md)。

|方法与路径|说明|
|---|---|
|GET /admin/content-options|返回可选动作与 HTTPS 外链域名|
|GET /admin/content/{kind}|q、group、state、page、size。默认每页 10 条，最多 50 条，缺省状态排除 deleted。计数遵循关键词和分组条件|
|GET /admin/content/{kind}/{id}|查看当前版本和完整字段|
|POST /admin/content/{kind}|title、rank、payload，revision 默认为 0。创建草稿|
|PUT /admin/content/{kind}/{id}|传完整字段和当前 revision，在架内容保存后立即发布|
|DELETE /admin/content/{kind}/{id}?revision=3|将草稿或下架内容移至回收站|
|POST /admin/content/{kind}/batch|action 可为 publish、offline、delete、restore。items 为 1 至 50 个包含 id 和 revision 的对象。任一失败全部回滚|
|GET /admin/content/{kind}/{id}/history|按版本倒序分页，含动作、操作者、时间和内容快照|
|POST /admin/content/{kind}/{id}/revert|source 为旧版本序号，revision 为当前序号。仅草稿或下架内容可操作，生成新草稿|
|GET /admin/content/exercise/{id}/impact|在架模板引用清单及兼容替代动作|
|POST /admin/content/exercise/{id}/replace|传原动作 revision、target 及 routines。后两项分别是一个替代动作和全部受影响模板的 id、revision 引用。核对后一次替换并下架原动作|
|POST /admin/media|请求体直接发送静态 JPG、PNG、WebP 图片字节，最多 2 MB、1200 万像素。返回 path 供编辑器保存|
|GET /admin/media/{token}|员工预览 WebP，包括尚未发布的图片|

## App 接口

从 App 网关访问，主实例为 8102，独立手机实例为 8101。两者均可通过 POST /auth/register 注册普通用户或 POST /auth/login 登录。账号归属所连接的实例。访问令牌由前端保存在内存，后续请求携带 `Authorization: Bearer <token>`。刷新令牌通过 HttpOnly、SameSite=Strict Cookie 自动发送，限定认证路径。跨域开发要带 credentials 并配置精确来源。本地直连后端时可通过 [FastAPI 文档](http://127.0.0.1:8000/docs) 查看字段，默认 Compose 不暴露该端口。

|方法和相对路径|用途|
|---|---|
|POST /auth/register|name、email、password，密码 8 至 128 位|
|POST /auth/login|email、password，返回 data.token|
|POST /auth/refresh、/auth/logout|原子轮换或作废 Refresh Token|
|GET /me、PUT /me|读写个人资料、方向、水平、工作日分钟、休息日分钟、时区、提醒时间、偏好与主题|
|GET /goals、POST /goals|目标列表或创建草稿及规划运行，返回运行记录|
|GET /goals/{gid}|今日页、计划、统计、任务、打卡、报告、版本与消息|
|GET /goals/{gid}/versions/{number}|查看历史快照|
|POST /goals/{gid}/milestones/{pid}|用户确认当前版本里程碑达成|
|GET /goals/{gid}/tasks?day=YYYY-MM-DD|按用户当地日期查询|
|PATCH /tasks/{tid}|带 revision 可更新 status、actual、note、link，延期需 postponed_to|
|GET /content|按用户当地日期返回公告、已上架方向、快捷问题和教程摘要。App 按目标类型展示|
|GET /content/articles/{id}|已发布教程正文、封面与相关链接|
|GET /content/training|每组可用训练条件及其首选 A/B 模板名称，与排程共用筛选逻辑|
|GET /exercises|按排序值返回已上架动作、版本号、图解、步骤和相关链接|
|GET /tasks/{tid}/exercises/{key}|限本人任务实际引用的动作版本，原动作下架后仍可查看|
|GET /media/{token}|公开读取曾发布的 WebP 字节，无 JSON 包装，草稿图片不可读|
|GET /goals/{gid}/brief?day=YYYY-MM-DD|指定日期的阶段、周目标、任务、实绩、下一项和打卡状态，默认用户当地今天|
|GET /goals/{gid}/training?days=7|训练统计、实际组与近 1 至 100 天的历史|
|POST /tasks/{tid}/sets|传 exercise_id、number、value、effort、revision、nonce，可选 kg 和最后一组的总分钟数 actual，返回最新 brief|
|DELETE /tasks/{tid}/sets/{sid}?revision=0|仅限今天尚未打卡的最近一组，返回最新 brief|
|POST /goals/{gid}/checkins|提交打卡，生成异步反馈。若要同时完成当日健身恢复任务，传入该任务的 recovery_revision|
|GET /goals/{gid}/adjustments|历史提案与差异|
|POST /goals/{gid}/jobs/{kind}|plan、daily、review、assistant 或 summary。可传 message、minutes 和幂等 nonce|
|GET /runs?gid=...、GET /runs/{rid}|运行列表支持 kind=assistant 筛选，详情含事件、调用和总 Token|
|POST /runs/{rid}/resume|提交 gate、answer 或 accept、version，恢复同一检查点|
|POST /runs/{rid}/retry、/cancel|用空 JSON 对象请求重试或协作取消|
|GET /runs/{rid}/events|Bearer 鉴权的 SSE|
|GET /memories、POST /memories|查询或添加 content|
|PUT /memories/{mid}、DELETE /memories/{mid}|修改或删除当前用户的某条记忆|
|GET /notifications|个人通知与待办，未创建目标时也可使用|
|POST /notifications/{nid}/seen|标为已读|

分页查询使用 page（1 至 10000）和 size（1 至 100）。几类典型请求如下，开始日期改为当前当地日期。

```json
{
  "title": "Java 转型 AI 应用开发",
  "description": "已有 Java 后端经验",
  "direction": "编程开发",
  "level": "熟悉 Spring Boot",
  "minutes": 60,
  "start": "2026-12-18"
}
```

当 output.type 为 clarify 时提交补充信息，使用 output.gate 原值。

```json
{"answer":"独立实现可部署的 Agent 应用","gate":"<gate>"}
```

当 output.type 为 approve 时，使用本次 output.gate 和 output.base。首次基准为 0。

```json
{"accept":true,"version":0,"gate":"<gate>"}
```

提交当天反馈时区分任务实际耗时和当日总投入。

```json
{"day":"2026-12-18","completed":"跑通虚拟环境","actual":35,"difficulty":"时间碎片化","achievement":"可以复现环境","score":4,"tomorrow":"会议较多","available":25}
```

## 事件协议

使用 fetch 读取 text/event-stream。通过 Last-Event-ID 请求头或 cursor 查询参数从指定事件之后继续。前端按 id 单调推进，等待、成功、失败或取消时重新读取详情。服务端输出示例如下。

```text
id: 12
event: progress
data: {"id":12,"node":"Evaluation","status":"RUNNING","message":"正在评估计划","duration_ms":0,"detail":{}}

: keep-alive

```

创建健身目标可传 `"direction":"健身训练"` 和 `"training":{"focus":"全身均衡","gear":"徒手","frequency":3,"standing_only":false}`。任务的 workout 保存有序动作和各自 sets、target、rest。训练任务通过逐组接口结算，提前结束可 PATCH 为 SKIPPED 并保留记录。每个请求应使用独立 nonce，网络超时重试沿用相同值。

助手的 output 包含 answer、action、brief、week、previous、exercise_id、suggestions 以及可选 proposal_id。查询范围固定为登录账号的指定目标。普通请求按已验证账号限流，匿名请求、登录和注册按对端地址限流。

活动流每 12 秒发送心跳。助手回答与训练快照通过受保护的运行详情读取，助手最终事件不复制正文。最终 detail 包含公开结果、等待标识或错误，单个事件不含原始提示和凭证。Redis 临时不可用时依然可以从事件表读回进度。
