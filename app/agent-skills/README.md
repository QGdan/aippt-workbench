# 平台阶段方法

当前默认[presentation@14](workflows/presentation-v14.json)，五阶段、五个核心Skill。细分专业知识通过完整上游参考按页加载，不再把每一项知识表现为单独执行阶段。

| 阶段 | Skill |
| --- | --- |
| 资料与大纲 | ppt-content-plan@1 |
| 整体设计 | ppt-art-director@3 |
| 原生制作 | ppt-upstream-author@3 |
| 精修返修 | ppt-deck-editor@3 |
| 交付与桌面往返 | ppt-deliver@3 |

核心适配器为src/pptflow/agent/upstream_studio.py，上游完整目录为vendor/ppt-master，包含原始SKILL、参考、脚本和模板；许可与vendor-lock.json随附。内容策划仍使用已有大纲API。设置可展开核心方法与来源。

旧presentation@1—13及其方法目录保留恢复历史任务，不是当前默认流程。agent-skills/upstream/ppt-master是早期方法快照，当前执行引擎使用vendor/ppt-master。

自1.7.0起production/refinement/delivery相关方法为@3，设计包来自app/template-packs，任务使用资源快照，旧@2与presentation@13继续支持历史记录。当前1.11.0同时保留SVG重构与明确选用的原版PPTX文字填充路径；新SVG任务增加结构化蓝图、原文回查及参考章节选择，见[实现说明](../docs/studio-context.md)。
