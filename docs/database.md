# 数据库设计

业务表由 backend/alembic/versions/0001_initial.py 创建，0002_training.py 为已有目标增加可空的 training 偏好，为任务增加默认空数组的 workout 和独立训练组表。0003_staff.py 新增员工账号、员工会话、访问审计和可空的 users.last_login。已有用户在下次登录后显示最近登录时间。员工账号与 users 独立，角色由数据库约束为 admin 或 operator。只有会话摘要入库，审计含员工编号、动作、资源编号、时间和请求标识。0004_content.py 引入内容表、不可变版本和图片。仅迁移时读取 app/content_seed.json，已有动作沿用原键。旧任务未指定动作版本时按第 1 版读取。PostgreSQL 迁移先启用 vector 扩展。LangGraph 的四张检查点表由 app.setup 管理，业务 Alembic 比对明确忽略它们。SQLite 本地测试把向量列映射为 JSON，独立文件存检查点。

```mermaid
erDiagram
    staff_accounts ||--o{ staff_sessions : authenticates
    staff_accounts ||--o{ staff_audit : accesses
    staff_accounts |o--o{ app_content : edits
    app_content ||--|{ content_revisions : versions
    staff_accounts ||--o{ content_pictures : uploads
    users ||--|| user_profiles : owns
    users ||--o{ refresh_tokens : rotates
    users ||--o{ goals : creates
    goals ||--o| plans : activates
    plans ||--|{ plan_versions : versions
    plan_versions ||--|{ plan_phases : contains
    plan_versions ||--|{ weekly_plans : schedules
    plan_versions ||--o{ daily_tasks : issues
    plan_phases ||--o{ daily_tasks : groups
    goals ||--o{ daily_tasks : tracks
    daily_tasks ||--o{ training_sets : records
    goals ||--o{ training_sets : scopes
    goals ||--o{ daily_checkins : logs
    goals ||--o{ weekly_reviews : evaluates
    goals ||--o{ plan_adjustments : proposes
    goals ||--o{ agent_runs : launches
    agent_runs ||--o{ agent_run_events : emits
    agent_runs ||--o{ llm_call_logs : consumes
    agent_runs ||--o| plan_versions : commits
    agent_runs ||--o{ daily_tasks : generates
    agent_runs ||--o| weekly_reviews : reports
    agent_runs ||--o| plan_adjustments : compares
    users ||--o{ user_memories : remembers
    users ||--o{ notifications : receives
```

|表|主要约束与用途|
|---|---|
|app_content|key 唯一。按 kind、state、rank、id 索引。JSON 按种类校验，revision 防止过期写入|
|content_revisions|key 和 revision 联合唯一。每次编辑、状态变更和替换添加快照。训练保留当时的动作与模板版本号|
|content_pictures|随机 token 唯一，保存重编码后的 WebP。仅随内容发布过的图片可在 App 按 token 获取|
|users / user_profiles|邮箱规范化后唯一，资料 user_id 唯一。个人资料不接受模型直接覆盖|
|refresh_tokens|随机凭据仅存 SHA-256 摘要，条件更新保障单次消费|
|goals / plans|每目标一份生效计划，plans.version 是乐观锁|
|plan_versions|唯一 (plan_id, number)，run_id 唯一，document 保存确认时的路线、初始行动及调整预算|
|plan_phases|按版本查询，阶段首尾和验收要求，单个里程碑及 reached 标记与阶段同存|
|weekly_plans|每版本和周序号唯一|
|training_sets|实记动作 ID、组号、次数或秒数、可选重量、体感。唯一 (task_id, exercise_id, number) 和 (user_id, nonce)，写入时条件更新任务 revision。|
|daily_tasks|外键关联目标、版本、阶段和运行。唯一 (goal_id, day, slot, version_id)，索引 (goal_id, active, day)。手动延期复制使用 100 起的槽位|
|daily_checkins|唯一 (goal_id, day)，次日可用时间、成果、评分和反馈|
|weekly_reviews / plan_adjustments|每次运行至多一条报告或提案。统计和文本分列，变更含基准版本与逐项差异|
|agent_runs|唯一 workflow_id 和 (user_id, dedup)，状态索引供恢复扫描。context 与 decision 不经通用序列化返回|
|agent_run_events|按 (run_id, id) 读取。id 为 SSE 游标，不保证同一工作流连续|
|llm_call_logs|按运行和节点记录模型、用量、延时和状态，无原始响应|
|user_memories|每账号精确文本去重，保存来源、更新时间、可空的 1536 维向量|
|notifications|按用户与调度键唯一，支持已读标记|

## 一致性与保留

业务主键使用整数，外键和归属字段见 app/models.py。个人数据在 Store 中附加 user_id，版本、阶段和事件经已授权的父记录读取。统计批量加载指定窗口的行动与打卡，不在行动循环中逐行查库。

所有时间戳使用 UTC，业务日期为用户时区的 DATE。写入版本前锁目标行，再比对预览窗口和版本。条件更新影响行数必须为一，旧的未来待办设为 inactive，新增版本和新行动一起提交。延期、已结算、已开始和历史工作不会被自动重写。运行级唯一约束让节点重放可复用已落库结果。

删除某条长期记忆会从后续检索中移除它。既有复盘、运行快照、检查点和备份可能仍有原文，生产环境应按实际需求设置保留周期及备份访问控制。
