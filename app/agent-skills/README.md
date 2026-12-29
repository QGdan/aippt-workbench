# 平台阶段方法

<!-- current-workflow -->

当前默认 [presentation@85](workflows/presentation-v85.json)。下表由工作流注册文件同步，历史方法保持原修订。

| 阶段 | 当前方法 |
| --- | --- |
| planning | `ppt-material-intake@3`、`ppt-content-plan@4`、`ppt-outline-dialog@3` |
| design | `ppt-deck-director@3`、`ppt-resources@7`、`ppt-art-director@58`、`ppt-chapter-layout@2`、`ppt-brief-layout@1`、`ppt-page-gallery@1` |
| production | `ppt-upstream-author@23`、`ppt-svg-author@1`、`ppt-flow-diagram@2`、`ppt-data-bind@1`、`ppt-asset-create@1`、`ppt-native-fill@2` |
| refinement | `ppt-deck-editor@6` |
| delivery | `ppt-supervisor@2`、`ppt-deliver@12` |

<!-- /current-workflow -->

Skill 负责内容与设计取舍，路线工具负责具体格式与对象写入，工作流记录实际阶段。原生模板规则统一来自本任务冻结的 `pack.json`，不在驱动或通用 Skill 中猜测清理品牌、日期、来源等对象。

当前路线由 `src/pptflow/agent/routes.py`解析并冻结，与当前 Codex 驱动分工。原生模板适配和 SVG 原生制作沿用已有内核；整页图像路线尚未接入。观众页面保留主题事实，出处、署名与提示只进讲稿。制作工具 `speakerNotesAppend` 补写本页说明。历史 presentation@17 在同一任务内针对实际检查或页图问题修复并复验；未知结果的付费请求不自动重发，真实错误不自动续跑。

上游固定源码与转换契约继续在 `vendor/ppt-master`；仅 SVG 路线按需使用。旧方法与工作流保留给冻结历史任务，目录存在不等于当前会执行。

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
| [ppt-art-director-v10/](ppt-art-director-v10/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v11/](ppt-art-director-v11/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v12/](ppt-art-director-v12/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v13/](ppt-art-director-v13/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v14/](ppt-art-director-v14/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v15/](ppt-art-director-v15/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v16/](ppt-art-director-v16/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v17/](ppt-art-director-v17/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v18/](ppt-art-director-v18/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v19/](ppt-art-director-v19/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v2/](ppt-art-director-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v20/](ppt-art-director-v20/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v21/](ppt-art-director-v21/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v22/](ppt-art-director-v22/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v23/](ppt-art-director-v23/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v24/](ppt-art-director-v24/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v25/](ppt-art-director-v25/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v26/](ppt-art-director-v26/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v27/](ppt-art-director-v27/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v28/](ppt-art-director-v28/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v29/](ppt-art-director-v29/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v3/](ppt-art-director-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v30/](ppt-art-director-v30/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v31/](ppt-art-director-v31/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v32/](ppt-art-director-v32/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v33/](ppt-art-director-v33/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v34/](ppt-art-director-v34/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v35/](ppt-art-director-v35/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v36/](ppt-art-director-v36/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v37/](ppt-art-director-v37/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v38/](ppt-art-director-v38/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v39/](ppt-art-director-v39/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v4/](ppt-art-director-v4/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v40/](ppt-art-director-v40/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v41/](ppt-art-director-v41/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v42/](ppt-art-director-v42/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v43/](ppt-art-director-v43/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v44/](ppt-art-director-v44/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v45/](ppt-art-director-v45/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v46/](ppt-art-director-v46/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v47/](ppt-art-director-v47/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v48/](ppt-art-director-v48/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v49/](ppt-art-director-v49/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v5/](ppt-art-director-v5/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v50/](ppt-art-director-v50/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v51/](ppt-art-director-v51/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v52/](ppt-art-director-v52/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v53/](ppt-art-director-v53/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v54/](ppt-art-director-v54/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v55/](ppt-art-director-v55/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v56/](ppt-art-director-v56/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v57/](ppt-art-director-v57/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v58/](ppt-art-director-v58/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v6/](ppt-art-director-v6/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v7/](ppt-art-director-v7/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v8/](ppt-art-director-v8/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-art-director-v9/](ppt-art-director-v9/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-asset-create-v1/](ppt-asset-create-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-brief-layout-v1/](ppt-brief-layout-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-brief-to-story/](ppt-brief-to-story/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-brief-to-story-v2/](ppt-brief-to-story-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-brief-to-story-v3/](ppt-brief-to-story-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-chapter-layout-v1/](ppt-chapter-layout-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-chapter-layout-v2/](ppt-chapter-layout-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-content-plan-v1/](ppt-content-plan-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-content-plan-v2/](ppt-content-plan-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-content-plan-v3/](ppt-content-plan-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-content-plan-v4/](ppt-content-plan-v4/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-data-bind-v1/](ppt-data-bind-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-data-express/](ppt-data-express/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-data-express-v2/](ppt-data-express-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-data-express-v3/](ppt-data-express-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-director-v1/](ppt-deck-director-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-director-v2/](ppt-deck-director-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-director-v3/](ppt-deck-director-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-editor-v1/](ppt-deck-editor-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-editor-v2/](ppt-deck-editor-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-editor-v3/](ppt-deck-editor-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-editor-v4/](ppt-deck-editor-v4/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-editor-v5/](ppt-deck-editor-v5/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deck-editor-v6/](ppt-deck-editor-v6/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v1/](ppt-deliver-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v10/](ppt-deliver-v10/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v11/](ppt-deliver-v11/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v12/](ppt-deliver-v12/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v2/](ppt-deliver-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v3/](ppt-deliver-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v4/](ppt-deliver-v4/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v5/](ppt-deliver-v5/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v6/](ppt-deliver-v6/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v7/](ppt-deliver-v7/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v8/](ppt-deliver-v8/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-deliver-v9/](ppt-deliver-v9/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-flow-diagram-v1/](ppt-flow-diagram-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-flow-diagram-v2/](ppt-flow-diagram-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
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
| [ppt-native-fill-v1/](ppt-native-fill-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-native-fill-v2/](ppt-native-fill-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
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
| [ppt-page-gallery-v1/](ppt-page-gallery-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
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
| [ppt-resources/](ppt-resources/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-resources-v2/](ppt-resources-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-resources-v3/](ppt-resources-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-resources-v4/](ppt-resources-v4/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-resources-v5/](ppt-resources-v5/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-resources-v6/](ppt-resources-v6/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-resources-v7/](ppt-resources-v7/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-speaker-notes/](ppt-speaker-notes/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-speaker-notes-v2/](ppt-speaker-notes-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-speaker-notes-v3/](ppt-speaker-notes-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-supervisor-v1/](ppt-supervisor-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-supervisor-v2/](ppt-supervisor-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-svg-author-v1/](ppt-svg-author-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-template-workspace/](ppt-template-workspace/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v1/](ppt-upstream-author-v1/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v10/](ppt-upstream-author-v10/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v11/](ppt-upstream-author-v11/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v12/](ppt-upstream-author-v12/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v13/](ppt-upstream-author-v13/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v14/](ppt-upstream-author-v14/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v15/](ppt-upstream-author-v15/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v16/](ppt-upstream-author-v16/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v17/](ppt-upstream-author-v17/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v18/](ppt-upstream-author-v18/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v19/](ppt-upstream-author-v19/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v2/](ppt-upstream-author-v2/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v20/](ppt-upstream-author-v20/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v21/](ppt-upstream-author-v21/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v22/](ppt-upstream-author-v22/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v23/](ppt-upstream-author-v23/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v3/](ppt-upstream-author-v3/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v4/](ppt-upstream-author-v4/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v5/](ppt-upstream-author-v5/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v6/](ppt-upstream-author-v6/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v7/](ppt-upstream-author-v7/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v8/](ppt-upstream-author-v8/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ppt-upstream-author-v9/](ppt-upstream-author-v9/README.md) | 子目录职责、文件与调用说明见入口。 |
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
