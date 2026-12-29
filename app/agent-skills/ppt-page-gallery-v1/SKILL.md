---
name: ppt-page-gallery
description: 用真实文案和已登记素材生成整页候选，以实图比较阅读路径，交主管选稿。
---

# 单页构图候选

仅限整稿一页、已保存自由页蓝图且工单实际提供 `ppt_compose`。多页稿中的单页章节不适用；`studyPages` 用章节试排。锁定原版和必须逐边控制的流程图交专用方法。先直接读 `ppt_context(slideId=…,includeNotes=true)` 核对真实要点、当前蓝图和素材；未登记的图片或数据先交相应方法。

1. 调 `ppt_compose` 时 `arguments` 可为 `{}`，由宿主按内容建议构图；不传 `slideId`、修订或 SVG。自定时用 `concept`，需要对照才加 `contrast`。每个方案用有效的字符串 `caseId`；`emphasis` 指向实际 `bN`，`parts` 中图片或图表的 `ref` 分别用真实素材或数据集 ID。保持事实和限定一致，改变读者先看到什么、如何核实，而非只换颜色。
2. 核对 `page_ready`、`slideId` 和每张有效实图对应的 `proofId`。对照标题入口、证据尺度、裁切、断行及限定是否可读，结合 `failures` 和 `sharedIssues` 报告风险。只有一张就只描述这一张，不能声称已择优。

成功已保存可编辑候选，交主管最近一轮的有效 `proofId` 和可见取舍，不再写页、选稿或发布。失败时说明缺失引用或渲染问题，保留既有样张，不把旧图当作本轮结果，不自动重试。
