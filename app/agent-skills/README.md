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

当前production/refinement/delivery相关方法为@3，设计包来自app/template-packs，任务使用资源快照，旧@2与presentation@13继续支持历史记录。当前产品同时保留SVG重构与明确选用的原版PPTX内容适配路径；新SVG任务增加结构化蓝图、原文回查及参考章节选择，见[实现说明](../docs/studio-context.md)。

<!-- directory-inventory -->

## 目录、版本与调用

项目内冻结 Skill / workflow 注册表；由 pptflow.agent.skills 加载，不是宿主全局 Skill。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [deck-compose/](deck-compose/README.md) | 子目录职责、文件与调用说明见入口。 |
| [deck-context/](deck-context/README.md) | 子目录职责、文件与调用说明见入口。 |
| [deck-deliver/](deck-deliver/README.md) | 子目录职责、文件与调用说明见入口。 |
| [deck-export/](deck-export/README.md) | 子目录职责、文件与调用说明见入口。 |
| [deck-image/](deck-image/README.md) | 子目录职责、文件与调用说明见入口。 |
| [deck-inspect/](deck-inspect/README.md) | 子目录职责、文件与调用说明见入口。 |
| [deck-revise/](deck-revise/README.md) | 子目录职责、文件与调用说明见入口。 |
| [deck-vision/](deck-vision/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v1/](ppt-art-director-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v2/](ppt-art-director-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v3/](ppt-art-director-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-brief-to-story/](ppt-brief-to-story/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-brief-to-story-v2/](ppt-brief-to-story-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-brief-to-story-v3/](ppt-brief-to-story-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-content-plan-v1/](ppt-content-plan-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-data-express/](ppt-data-express/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-data-express-v2/](ppt-data-express-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-data-express-v3/](ppt-data-express-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-editor-v1/](ppt-deck-editor-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-editor-v2/](ppt-deck-editor-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-editor-v3/](ppt-deck-editor-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v1/](ppt-deliver-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v2/](ppt-deliver-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v3/](ppt-deliver-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-image-plan/](ppt-image-plan/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-image-plan-v2/](ppt-image-plan-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-image-plan-v3/](ppt-image-plan-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-local-refine/](ppt-local-refine/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-local-refine-v2/](ppt-local-refine-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-local-refine-v3/](ppt-local-refine-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-material-intake/](ppt-material-intake/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-material-intake-v2/](ppt-material-intake-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-material-intake-v3/](ppt-material-intake-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-material-understand/](ppt-material-understand/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-material-understand-v2/](ppt-material-understand-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-material-understand-v3/](ppt-material-understand-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-motion-narration/](ppt-motion-narration/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-native-author/](ppt-native-author/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-native-author-v2/](ppt-native-author-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-native-author-v3/](ppt-native-author-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-office-handoff/](ppt-office-handoff/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-office-handoff-v2/](ppt-office-handoff-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-office-handoff-v3/](ppt-office-handoff-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-outline-dialog/](ppt-outline-dialog/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-outline-dialog-v2/](ppt-outline-dialog-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-outline-dialog-v3/](ppt-outline-dialog-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-outline-finalize/](ppt-outline-finalize/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-outline-finalize-v2/](ppt-outline-finalize-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-outline-finalize-v3/](ppt-outline-finalize-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-outline-plan/](ppt-outline-plan/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-outline-plan-v2/](ppt-outline-plan-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-outline-plan-v3/](ppt-outline-plan-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-page-layout/](ppt-page-layout/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-page-layout-v2/](ppt-page-layout-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-page-layout-v3/](ppt-page-layout-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-polish/](ppt-polish/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-polish-v2/](ppt-polish-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-publish-export/](ppt-publish-export/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-publish-export-v2/](ppt-publish-export-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-publish-export-v3/](ppt-publish-export-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-quality-draft/](ppt-quality-draft/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-quality-draft-v2/](ppt-quality-draft-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-quality-draft-v3/](ppt-quality-draft-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-reference-rebuild/](ppt-reference-rebuild/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-speaker-notes/](ppt-speaker-notes/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-speaker-notes-v2/](ppt-speaker-notes-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-speaker-notes-v3/](ppt-speaker-notes-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-template-workspace/](ppt-template-workspace/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v1/](ppt-upstream-author-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v2/](ppt-upstream-author-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v3/](ppt-upstream-author-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-visual-review/](ppt-visual-review/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-visual-review-v2/](ppt-visual-review-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-visual-system/](ppt-visual-system/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-visual-system-v2/](ppt-visual-system-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-visual-system-v3/](ppt-visual-system-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [upstream/](upstream/README.md) | 子目录职责、文件与调用说明见入口。 |
| [workflows/](workflows/README.md) | 子目录职责、文件与调用说明见入口。 |
| [stage-catalog.json](stage-catalog.json) | 结构化配置、契约或数据；字段定义以文件为准。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
