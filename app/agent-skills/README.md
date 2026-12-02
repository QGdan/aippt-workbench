# 平台阶段方法

当前默认[presentation@13](workflows/presentation-v13.json)，五阶段、五个核心Skill。细分专业知识通过完整上游参考按页加载，不再把每一项知识表现为单独执行阶段。

| 阶段 | Skill |
| --- | --- |
| 资料与大纲 | ppt-content-plan@1 |
| 整体设计 | ppt-art-director@2 |
| 原生制作 | ppt-upstream-author@2 |
| 精修返修 | ppt-deck-editor@2 |
| 交付与桌面往返 | ppt-deliver@2 |

核心适配器为src/pptflow/agent/upstream_studio.py，上游完整目录为vendor/ppt-master，包含原始SKILL、参考、脚本和模板；许可与vendor-lock.json随附。内容策划仍使用已有大纲API。设置可展开核心方法与来源。

旧presentation@1—11及其方法目录保留恢复历史任务，不是当前默认流程。agent-skills/upstream/ppt-master是早期方法快照，当前执行引擎使用vendor/ppt-master。
