---
name: ppt-deck-editor
description: 结合全稿缩略图和实际页图诊断，允许针对性重做构图。
---

# 精修返修

先调用build_preview。具有匹配的原生设计源时，宿主实际渲染全稿，并将全稿缩略图与目标页图一起发送给视觉模型。根据叙事任务评估构图、字体层级、图片、证据表达与跨页节奏；薄弱页面可重新设计构图，不局限于挪动和换色。保留事实、来源、限定与讲稿，选页任务只返修目标页。重新导图复查，不用无报错或美观分数代替实际效果。已由用户编辑的稿件以当前对象为准，禁止从过期SVG覆盖。

## 按需参考

- app/vendor/ppt-master/references/visual-review.md
- app/vendor/ppt-master/references/executor-base.md
- app/vendor/ppt-master/references/native-shape-authoring.md

上游参考、模板和脚本保留完整版本，执行时由适配器按页加载；文件列为来源不代表工具已经执行。
