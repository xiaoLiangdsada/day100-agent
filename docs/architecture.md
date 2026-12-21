# Day100 架构

Day100 把目标拆成一个可审阅的 100 天路线图和滚动七天的执行窗口。用户拥有最终决策权。计划版本是确认时的快照，行动和打卡是执行事实。

```mermaid
flowchart LR
  WUI[员工 Web] --> N[后台网关 8100]
  N --> F[admin 静态资源]
  N -->|staff Cookie| A[FastAPI]
  UI[App 预览] --> G[App 网关 8102]
  APK[Android 内置资源] --> G
  G --> PUI[app 静态资源]
  G -->|JWT 与 SSE| A
  A --> S[应用服务与 Repository]
  S --> P[(PostgreSQL + pgvector)]
  A -->|投递 run_id| R[(Redis)]
  B[Celery Beat] --> R
  R --> W[Celery Worker]
  W --> G[LangGraph Supervisor]
  G --> T[LangChain 只读工具]
  T --> S
  G -->|受控写入| S
  G -->|Checkpoint| P
  G --> L[LLM Gateway]
  L --> M[Mock 或兼容模型]
  W -->|进度唤醒| R
  R -->|订阅| A
```

## 客户端与权限

Web 入口仅转发员工接口，App 网关禁止访问员工接口。网关覆盖 X-Day100-Client，后端对照请求路径和来源检查。鉴权分别使用 staff_sessions 与用户令牌。员工会话摘要、到期时间和启用状态由服务端核验。员工数据报表经 admin_repository 显式选择字段，管理员打开用户详情和员工打开运行诊断时写入审计。App 读取自己的计划与记录，后台不提供私人问答、打卡正文、记忆或审批接口。

管理端通过 api/content 和 services/content 写入共享内容。管理员提交时核对版本、状态、引用与媒体，更新内容、写版本快照和员工审计在同一事务内完成。PostgreSQL 以事务级咨询锁串行化短时内容写操作。App、训练编排和助手经 content_repository 读取上架版本。计划审批在保存时锁定和复核引用。既有训练按动作键及版本查快照，访问前先验证任务归属。

Android 通过 WebView 加载包内页面及初始动作图，在配置的同源地址请求接口。演示环境的 8101 和 8103 分别替换图中的 8102 和 8100，数据卷与主环境分离。

## 边界与选型

API、Worker 和 Beat 共享一个 Python 包和后端镜像。拆分进程可隔离耗时推理，事务和授权仍在同一套业务代码里。Celery 以 Redis 为消息代理，结果及事件保存在数据库中。接口层在 app/api，读写经 Store 限定账号，跨表事务在 services 中。模型不持有数据库连接。

PostgreSQL 负责唯一性、事务、并发版本校验和精确统计。pgvector 与关系数据共用授权边界。开发时可切换 SQLite 及本地线程，保留同一套图和模型 Schema。Redis 负责限流计数、队列和实时唤醒，浏览器断线后可按事件序号重读数据库。

两个前端分别初始化 React Router 和 TanStack Query。App 使用 Tailwind、Radix Slot 与主题变量，首页提供今日行动、训练与下一步建议。员工控制台使用独立的样式和报表组件。Recharts 只展示服务端真实数据。

## 从目标到变更

```mermaid
sequenceDiagram
  actor U as 用户
  participant A as API
  participant D as 业务库
  participant W as Worker / Graph
  U->>A: 创建目标
  A->>D: 存草稿与 PENDING
  A-->>U: run_id
  A->>W: 经 Redis 排队
  W->>D: 分析、写事件、保存图检查点
  U->>A: 订阅事件流
  A-->>U: 实时节点与补充问题
  U->>A: 补充资料
  A->>W: 恢复对应中断
  W->>D: 规划、生成行动、评估、等待确认
  U->>A: 接受草案
  A->>W: 恢复审批
  W->>D: 事务写入 V1、阶段、周目标与行动
  U->>A: 完成行动、打卡、复盘
  W->>D: 查实际记录，存报告和差异
  U->>A: 基于 V1 确认
  W->>D: 比对预算与版本，仅替换未来待办，生成 V2
```

## 算法边界

- 阶段无固定数量，要求连续覆盖第 1 至 100 天。每周目标共 15 个，最后一周两天。Mock 选用模板，实际模型负责语义规划。
- 任务组合以当地日历为单位。总分钟数不得超过目标、个人偏好和次日预算中的较小值。已排任务在降低预算时保留到提案获批，避免擅自修改。
- 实际时长按日取值。有打卡时采用打卡值，否则合计目前的任务实际耗时。七日统计使用含当日的滚动窗口。趋势按计划周分桶。
- 里程碑达成由用户标记，完成率按截至当前日期的有效任务计算，未开始的未来行动不计入分母。时间进度按计划第几天计算。
- 运行状态与 LangGraph 路由见 [工作流](agent-workflow.md)。表关系见 [数据库](database.md)。
