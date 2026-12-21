# 开源版验证记录

公开版包含 API、异步执行器、数据库迁移、移动端、Android 外壳、运营后台、部署脚本、测试及静态教学资源。开发环境的账号、数据库、调用导出和模型权重未随库发布。

## 路由验证

在 backend 目录运行 `uv run pytest -q tests/test_dialogues.py::test_route_contract`。测试注入结构化分类结果，检查服务端路由和工具边界。132 条用例覆盖 19 类主意图与复合意图，不代表真实模型语义准确率。真实模型使用前需独立验证端点与部署环境。

## 验收范围

前端检查使用 frontend/package.json 中的 lint、typecheck 和 build。真实模型、手机和视频端到端验收依赖用户自己的运行环境与测试数据。具体说明见 [开发指南](development.md) 及 [教学说明](lessons.md)。

本地验证通过后端 Ruff、前端 ESLint、TypeScript 和两个前端的生产构建。后端全量复测 222 条通过，1 条真实模型测试因未启用 RUN_LIVE 跳过。限流测试首次跨分钟失败，单独重跑和整套复测均通过。
