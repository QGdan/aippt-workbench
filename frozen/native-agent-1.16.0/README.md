# 原生 Agent 驱动冻结快照

冻结自产品 1.16.0，日期 2026-12-04。`goal.py` 保存原生决策循环、请求和决策契约及提示词；`drivers.py` 保存决策驱动接口与模型驱动。文件是历史源码快照，当前运行链不加载它们。历史请求中缺少 driver 表示 studio。

原入口为 `pptflow.agent.workbench` → `goal.run_goal` → `drivers.ModelDecisionDriver`，依赖当时的 agent 工具、skills、conversation、providers、任务存储和共享演示文稿服务；共享 PPT 工具、图表、编译器及 Office 并未冻结。旧任务、Skill 快照及用户数据不包含在此目录。

将来恢复时，先对照当前代码和历史 Git 版本审查依赖、契约和安全边界，再明确设计迁移、实现并主动重新接入入口与界面；本快照不会自动启用，也不应直接覆盖当前代码。
