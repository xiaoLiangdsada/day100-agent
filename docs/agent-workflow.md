# 工作流、工具与记忆

入口在 backend/app/agents/workflows.py，节点在 nodes.py，持久化在 services/plans.py 和 services/jobs.py。

```mermaid
flowchart TD
    S[Supervisor 按 kind 分流] --> A[LoadUserContext]
    A --> G[GoalAnalysis]
    G -->|缺资料| Q[Clarify 中断]
    Q -->|resume| G
    G -->|充分| P[Planning]
    P --> T[TaskGeneration]
    T --> E[Evaluation]
    E -->|未通过且可再修改| P
    E -->|通过或耗尽两轮| H[HumanApproval]
    H -->|同意且硬约束通过| DB[Persist]
    H -->|拒绝| X[结束，不应用]
    A --> D[LoadPlan]
    D --> L[LoadRecentProgress]
    L --> DT[TaskGeneration]
    DT --> DV[ValidateTasks]
    DV --> DB
    D --> B[LoadStatistics]
    B --> R[RetrieveMemory]
    R --> V[Review]
    V -->|无需调整| F[保存报告并结束]
    V -->|有偏差或主动请求| J[Adjustment]
    J --> JT[TaskGeneration + ValidateTasks]
    JT --> C[Compare]
    C --> H
```

## 状态与审批

三张主图按 kind 独立编译。State 持有 rid、asof、params、目标、资料、分析、路线、窗口、任务、评估、统计、提案、审批与最终结果。通过工作流标识和可选的会话标识构造 thread_id，用 PostgreSQL Saver 或本地 SQLite Saver 保存状态。图步上限由运行策略控制。每个节点写入公开的开始、结束事件与耗时。

|业务状态|含义与恢复策略|
|---|---|
|PENDING|已入库，待投递或已收到用户决定|
|RUNNING|通过条件更新认领，重复消息不重复执行|
|WAITING_CONFIRMATION|图在 Clarify 或 HumanApproval 中 interrupt，返回问题或变更预览|
|SUCCESS|图已结束，可包含 rejected=true，拒绝时不写入新版本|
|FAILED|只保存公开错误，允许受限重试|
|CANCELLED|协作式取消，下一节点或调用边界终止。进入 Persist 后不再接受取消|

恢复时先读取检查点。有等待中的中断且决定的 gate 与中断 ID 一致才发送 Command(resume=...)。不同中断不会复用旧决定。只有未完成节点时从该检查点继续，已结束则复用结果。业务事务与检查点分属不同提交，通过 run_id 唯一性和窗口复查处理重放。检查点并不提供对外部模型调用的恰好一次保证。

## 节点与工具

分析节点返回结构化差距、风险和问题。规划先写路线再按日拆任务。Pydantic 校验连续范围、周数及任务字段，代码验证日期、合计分钟与重复标题，语义评估再检查难度及验收。最多返回规划两次。语义争议可人工复核，强制规则失败只能拒绝，不能强行落库。

日常调度只补缺日，周复盘读取任务、打卡、历史、里程碑和过去七天的对照数据。完成率、耗时偏差、连续遗漏、可用时间、主动请求或提前达成里程碑均可触发提案。调整只细化未来七天。旧提案遇到版本或任务变化会被拦截。打卡反馈、长期记忆提取、目标总结与助手分别使用短图。

app/agents/tools.py 定义 21 个 LangChain 只读工具。网关按节点发送工具白名单，在能力验证通过的模型上解析原生 tool_calls，把经参数校验的查询结果作为 tool 消息回传。Trace 分开显示图读取与模型选择。助手先执行 Session 和 UnderstandQuestion，按主意图、附加意图和目标状态选择 ReadPlan 或 ConversationContext，再进入 Assistant 和 ValidateAnswer。用户问候和通用知识问题不会固定附带当日计划。Assistant 解释事实，表格、推荐顺序和教程由服务端构造。涉及调整时检查明确请求与否定语义，由 followups 启动复盘审批。具体见 [训练与助手](training.md)。参数采用禁止额外字段的 Arguments，返回 Result。uid/gid 从已持久化的 Run 注入。默认上限 36 次，线程等待 10 秒，PostgreSQL 语句上限 7 秒。错误和耗时记入公开事件。

## 记忆与成本

短期上下文由图存储。目标、打卡、复盘结束后按运行键安排 Extract，把有长期价值的摘要写入 user_memories。用户可手工增删改。向量维数最多 1536，较短向量补零。按账号、模型空间、余弦阈值和 Top-K 查询。运营内容另建索引，只匹配在线版本。相同内容在账号内唯一。未配置、超时或维度不符时走文本匹配与更新时间排序。精确数值只从数据库和程序统计得到。

模型网关逐次记录耗时和供应商返回的 Token。Mock 用量为零。每次请求默认限制 22000 个字符，后台可调整，并有输出上限、进程内并发闸门与每次工作流调用次数上限。累计用量在下一次调用前检查，最后一次可能跨过软阈值。网络异常、429 与 5xx 指数退避，参数或认证错误立即终止。Worker 对暂时失败最多再尝试两次。密钥取自后端环境，模型只输出数据。提示词 v1 由文件提供，新草稿、测试和发布记录保存在数据库。

Beat 每分钟扫描本地日历和遗留任务。超过 16 分钟未更新的运行会被回收，有限次数后失败。SSE 使用 Redis 唤醒和数据库事件回放，心跳 12 秒。新工作流在创建时冻结模型路由、限额与提示词版本。停用对应模型会阻止其后续调用。切换已有老版本工作流前仍应先核对未完成的审批。
