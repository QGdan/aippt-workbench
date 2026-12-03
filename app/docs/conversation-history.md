> 历史接口与验证说明：相应高级流程不在当前轻量网页中暴露。当前产品范围见 [技术文档](../../AIPPT智能体技术实现文档.md)。

历史源码与已提交报告可查 [Git 历史](../../archive/HISTORY.md)；旧本地测试二进制已清理，本页历史路径不作为恢复或操作入口。

# 连续修改的历史预览与按轮找回 AG03d

日期：2026-11-30。完成任务后继续修改，原始要求、补充问答与公开结果仍完整保存在子任务的冻结上下文中。新任务不再每次把所有前轮文本都发给模型，而是先提供有限预览，需要细节时按轮读取。

## 使用

新任务使用默认目标模式，或选择「演示文稿制作与完善 · v5」。任务完成后通过「继续修改」提出新要求，例如「按第 2 轮要求调整首页」。Agent 可选择此前要求与问答 Skill，读取原文后继续现有改单页、编译或导出工具。读取历史是可选行动，不增加逐步确认。

只有当前关联任务链中的祖先轮次可读取。另建的独立任务不会自动带入其他任务或项目的历史。旧 Skill 冻结方法不增加新工具；需要当前方式时从新任务选择 v5。

## 模型预览与完整记录

新工具集 v5 的默认模式，以及允许 read_conversation 的 Skill，使用 previewVersion: 1。预览包含首轮与最近三轮，最多四轮；每轮目标最多 600 字符、摘要 400 字符，最近两条问答各保留问题 200 字符、回答 400 字符。roundNumber 保留原轮次，answerOffset 表明预览从哪条问答开始；truncated、omittedRounds 与 roundCount 明确指出省略情况。

这是确定性的文本投影，不是模型生成的语义记忆，也不是整个请求的 token 预算。完整 followupContext、工具观察和网页历史不删减；本地冻结历史仍会随轮次增长。当前轮的工具观察继续沿用原行动上限，新任务已增加带来源的语义记忆和当前轮观察裁剪，见 [1.0 实现](../../交付说明.md)；完整原始历史保留。

驱动器收到明确指导：不能根据预览省略推断用户没有提出要求；涉及较早约束或用户指定轮次时，按需读取原文。历史摘要不等同于事实核验，当前目标、操作范围和当前文稿仍为执行基准。

## 工具与 Skill

`read_conversation(roundNumber, answerOffset=0)` 返回该轮完整目标和公开摘要，以及从 offset 开始最多两条完整问答。nextAnswerOffset 不为空时可继续分页。参数只接受轮次和偏移，不接受其他任务 ID、项目路径或文件名；数据来自当前任务冻结上下文，不重新查询可能变化的父任务。

presentation@5 增加可选 recall 阶段与 deck-context@1。原 v1–v4 工作流、旧决策类型和提示保留；新普通模式使用 ConversationDecision，Skill 模式使用 ConversationSkillDecision。方法版本与工具范围仍通过 SkillRuntime 校验。

读取结果与其他工具一样保存为步骤观察，任务中断后复用已有记录。完整实现见 [conversation.py](../src/pptflow/agent/conversation.py)、[工具注册](../src/pptflow/agent/tools.py)和 [运行时方法](../agent-skills/deck-context/SKILL.md)。

测试与网页证据（归档原路径：`experiments/agent-conversation-20261130/README.md`）覆盖长记录预览、分页问答、被省略轮次找回、旧工具范围和恢复；通过本机接口夹具实际运行第七轮找回第二轮、改单页和 PPTX 编译。本轮未调用外部模型、生图或 Office。

后续 真实业务首轮验证（归档原路径：`experiments/agent-conversation-live-20261130/README.md`）曾遇连续 502；现已定位主 Agent 启用 JSON mode 却缺少明确 JSON 指令的问题，修复后 七轮真实修改全部通过（归档原路径：`experiments/provider-compatibility-20261130/README.md`），不再仅以夹具结果作为验收。

decisionContextVersion: 1 从工作流目录移除重复 inputSchema；当前新任务固定 v2，继续精简并增加明确 JSON 输出指令。参数 Schema、方法、工具范围和本地校验保留。无标记和 v1 的旧请求保持原形态，已保存记录不改写。目录精简本身没有解决 502，补齐 JSON mode 的必要指令后真实业务已验证通过。
