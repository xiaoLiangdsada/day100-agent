# Day100 项目介绍与面试准备

## 简介

Day100 面向有长期目标、但每天可用时间会变化的人。用户先描述成果和能力，系统会补问关键信息，再生成百日路线与首周行动。执行中，打卡和任务记录形成事实依据。周复盘可以提出调整建议，用户审阅差异后才产生新版本。

现场演示可先打开演示用户的 V1 与 V2，再用新账号创建一个缺少预期成果的目标。第一次中断说明如何收集信息，第二次中断展示如何审批，最后用两份基于同一版本的提案解释并发控制。

## 架构与难点

- FastAPI 与 Celery 共享模块化单体。HTTP 请求负责受理和权限检查，Worker 执行 LangGraph。Redis 负责传递消息，PostgreSQL 保存业务事实、事件和图检查点。
- 长周期规划需要同时保持方向和可变性。百日路线和 15 个周目标提供方向，详细行动只覆盖可执行窗口。调整需核对版本、窗口和时间预算。
- 中断恢复涉及两套持久化。数据库记录业务状态，图检查点保存节点状态。审批关联具体中断，业务写入通过事务和唯一约束抵御重放。
- 对话助手选择受控工具。具体用户、目标和数据库连接由服务端提供。统计由程序计算，模型负责解释。向量检索只用于筛选后的长期记忆。

## 可用于简历的项目描述

开发 Day100 个人目标执行平台，基于 FastAPI、LangGraph、Celery 和 PostgreSQL 实现目标澄清、百日规划、每日行动及周期复盘。通过持久化检查点支持人工审批与断点恢复，以事务和版本校验保护历史计划。实现受限的 LangChain 业务工具、pgvector 语义记忆与 SQL 降级，使用 SSE 传递可回放的节点事件。使用 React 和 TypeScript 实现中文工作台和变更审批，提供 Compose 部署、自动化测试及演示数据。

请仅在实际参与、理解并能现场讲解相应实现时使用。当前交付的端到端验证使用 Mock，没有真实模型质量或生产规模数据。

## 30 道问题与实现依据

以下后端相对路径以 backend/app 为根。前端和测试使用项目根相对路径。

|序号|面试问题|实现原理与源码位置|
|---|---|---|
|1|为什么用模块化单体？|身份、目标与版本共享事务。Worker 和 API 共用镜像，推理负载独立运行。见 main.py、workers.py、docker-compose.yml。|
|2|如何体现多 Agent 协作？|专业节点对同一 State 做部分更新，Supervisor 编译不同路径并裁决条件边。见 agents/workflows.py 的 supervisor 与 agents/nodes.py 的 State。|
|3|为什么路由不用模型决定？|流程类型、校验结果与审批已有结构化字段，直接使用条件边可减少请求并限制路径。见 agents/workflows.py 的 evaluate_route。|
|4|目标描述不充分时会发生什么？|Analysis 输出 questions，关键字段缺失时还有程序兜底。Clarify 中断等待用户，恢复后重新分析。见 agents/nodes.py 的 analyze、clarify。|
|5|如何证明首轮没有生成 100 天明细？|Roadmap 只含阶段和周目标。window 最多取七日，校验拒绝其他日期。见 schemas.py 的 Roadmap 和 services/plans.py 的 window、validate。|
|6|怎样防止阶段遗漏或重叠？|contiguous 用从 1 开始的游标逐段检查，最后必须恰好到 101。见 schemas.py。|
|7|如何避免评估无限循环？|只有评估失败才累加 fixes，最多两次回到规划。硬约束失败不能直接获批。见 agents/nodes.py 的 evaluate、approve 与 agents/workflows.py。|
|8|工具调用是怎样落地的？|助手使用 Intent 解析问题，服务端按场景调用固定的只读工具。LangChain 校验 Arguments 后用运行绑定的用户和目标查库。见 agents/tools.py 与 agents/coach.py。|
|9|如何阻止越权工具参数？|工具没有用户 ID 参数，禁止额外字段。按运行查出 uid/gid 后注入 Store。见 agents/tools.py 的 invoke、repository.py 的 query。|
|10|工具失控如何处理？|限制单次工作流的工具调用次数，线程等待和数据库查询设超时，异常生成失败事件。见 agents/tools.py。|
|11|为什么有两种 ID？|run.id 用于业务外键和队列消息，workflow_id 作为 LangGraph thread_id。request_id 保留入口链路。见 models.py 的 Run 和 agents/workflows.py 的 execute。|
|12|人工审批后怎样从原节点恢复？|读取图快照，比较决定与 interrupt ID，匹配后传入 Command。见 agents/workflows.py 的 pause、execute 与 services/jobs.py 的 transition。|
|13|Worker 进程中断后如何处理？|Beat 扫描长时间未更新的记录重新投递，图从检查点继续，写入时识别已存在版本。见 workers.py 的 recover 和 services/plans.py 的 persist。|
|14|重复投递是否会重复执行？|业务唯一键拦截重复创建，PENDING 到 RUNNING 的条件更新负责认领，外部推理仍可能因故障重放。见 services/jobs.py 的 submit、run_job。|
|15|SSE 如何实现断线恢复？|事件先持久化，Redis 消息只作唤醒。客户端保留最后的 ID，服务端按大于游标回放。见 services/events.py 和 frontend/app/src/api.ts。|
|16|浏览器如何带认证订阅事件？|fetch 带 Authorization 和 Last-Event-ID，逐段读取文本事件，AbortController 负责退出。见 frontend/app/src/api.ts 的 useRun。|
|17|每日任务总耗时怎样校验？|按用户当地日期合并目标、工作日、休息日、次日预算，按日累加任务分钟，写入前再核对。见 services/progress.py 的 capacity 与 services/plans.py 的 validate。|
|18|延期任务为何复制一条？|原行动进入 DEFERRED 并记下新日期，目标日创建独立待办，原日偏差保留。目标日容量不足会拒绝。见 services/plans.py 的 edit。|
|19|复盘如何避免重复计算投入时间？|先按天合计行动，再用打卡总投入覆盖同日数值。报告与统计分列保存。见 services/progress.py 的 statistics 和 models.py 的 Review。|
|20|怎样区分进度指标？|时间进度按起始日，完成率按有效任务，阶段另看行动完成数与用户确认的里程碑。见 services/progress.py、frontend/app/src/pages/Dashboard.tsx。|
|21|调整的触发依据有哪些？|完成率、实际投入比、连续未完成、可用时间、主动要求或提前完成阶段。见 core/config.py 和 agents/nodes.py 的 review。|
|22|两份提案同时通过怎么办？|先核对基准版本和任务快照，锁目标后按旧版本条件更新。冲突时整笔事务回滚。见 services/plans.py 的 persist、backend/tests/test_flow.py。|
|23|如何保护历史行动？|只将未来、待开始且符合预览的行动设为非活动，保留旧版本文档，手动延期行动另占槽位。见 services/plans.py 的 window、persist。|
|24|短期和长期记忆分别放在哪里？|本次运行的输入、判断与审批存在 State 和 Checkpointer，长期偏好与历史摘要存在用户记忆表。见 setup.py、agents/nodes.py 的 extract。|
|25|为什么统计信息不做向量检索？|精确天数、完成数和耗时依赖有边界的查询与计算，向量适合相似经历。见 services/progress.py 和 agents/memory.py。|
|26|Embedding 异常时怎么办？|维度校验失败、未配置或网络异常时，按文本匹配与更新时间读取同账号记录。见 agents/memory.py 的 embed、search。|
|27|如何处理模型超时与成本？|仅对特定瞬态错误指数退避。并发闸门、调用数、输入截断、输出上限及下一次调用前的累计用量检查共同约束成本。见 llm/gateway.py。|
|28|如何避免泄露提示、密码或密钥？|Argon2 处理口令，刷新凭据仅存摘要。结构化日志不写请求正文，模型请求留在后端。见 core/security.py、core/log.py、llm/gateway.py。|
|29|如何定位一次失败？|利用 request_id 关联运行和节点事件，查看失败字段、调用耗时和用量，再查 Worker 日志。见 services/events.py 的 describe 和 frontend/admin/src/Reports.tsx 的 RunDetail。|
|30|哪些结论已经通过实测？|Mock 下做了注册到 V2 的浏览器流程、重启后继续原中断、向量隔离与降级。外部模型效果仍需独立评估。见 frontend/e2e/product.spec.ts、scripts/verify_restart.py、scripts/verify_vector.py、backend/tests/test_live.py。|
