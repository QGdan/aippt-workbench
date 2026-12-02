# 项目运行时 Skills

此目录为后续“驱动 Agent → 工作流 → skill → 工具”保留可版本化的方法包。它们不是 Codex 个人技能，不会自动安装到用户技能目录。

当前参考工作流为 [presentation@6](workflows/presentation-v6.json)，包括整稿制作、页面精修、编译交付、文件检查、按需 PDF 导出、插图生成、此前要求读取及实际页图视觉意见八个可选目标阶段。每个 skill 由 `skill.json` 声明身份和可用工具，由 `SKILL.md` 提供方法。阶段不是固定执行清单。

只接受 `agent/skills.py` 显式注册的引用。调用工具需同时满足工作流、skill、任务模式和业务服务的范围。修改方法或工具列表时增加版本，已提交任务继续使用自己的冻结快照。

旧 [presentation@1](workflows/presentation.json) 、[presentation@2](workflows/presentation-v2.json) 和 [presentation@3](workflows/presentation-v3.json)、[presentation@4](workflows/presentation-v4.json) 保留明确 API 引用与历史恢复，冻结方法不自动升级。当前检查范围见 [检查说明](../docs/agent-quality.md)，Office 使用与边界见 [导出说明](../docs/agent-office.md)。

插图生成和发布由可选 deck-image@1 负责，使用独立生图设置；当前服务已实测，具体范围见 [生图说明](../docs/agent-images.md)。

连续修改时可选 deck-context@1 读取冻结历史，见 [历史说明](../docs/conversation-history.md)。

完整接口与后续驱动器接法见 [接入文档](../docs/skill-driven-agent.md)。网页「任务 → 执行方式」或 `GoalRequest.workflowRef` 可选择参考路径，默认仍按目标执行；任务详情显示实际使用的技能与工具。
