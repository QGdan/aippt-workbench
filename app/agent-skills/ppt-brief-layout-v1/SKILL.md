---
name: ppt-brief-layout
description: 按读者问题和证据确定本章阅读顺序，将视觉角色落实到获准对象。
---

# 页面蓝图与版式观察

本章尚无蓝图时使用。先直接读 `ppt_context(slideId=…,includeNotes=true)`，核对目标、原文、`titlePolicy` 与版式。已选原版用 `ppt_template_view(sourceSlide=…)` 看对应原页实图，原框不清再读 `ppt_context(sourceSlide=…)`。原页号不是目标页 ID。自由页无需看原版；资源未绑定则报缺口，不自行选件。

1. 先定第一眼看什么、下一眼如何核实。用对齐、尺度和留白表达主次，沿用章节风格，说明转场原因。流程页在 `visualBlueprint` 写清谁在何条件下把什么送到谁的哪一步，尤其是回流；审批和执行分开，不能只写整图占区。
2. 用 `ppt_save_design` 一次提交本章全部且仅本章页面。顶层按工单填 `rationale、visualStyle、palette、typography、motif、pages`。每项含 `slideId、visualBlueprint、relationship` 和单层 `blueprint`。蓝图用 `readerQuestion、takeaway、dominantVisual` 对齐问题、结论和主画面；`headline` 遵守原题策略。`evidenceGrouping` 说明可见依据及局限，`evidencePlacement` 写讲稿中的证据位置，`adjacentContrast、visualChoice` 说明转场和取舍。`designChoice` 写 `relation、layout、reason`，自拟布局用 `custom`。
3. `layoutPlan` 写 `compositionReason` 和依读序排列的 `flow`。每项写 `role、priority、contentIds`（原文 `title、b1…`），仅一组 `primary`，其余用 `support` 或 `qualification`。原版 `pageMode=template`、`layoutRef=sourceSlide`，可见原框含指定图框用数字 `sourceIds` 各绑一次；获准的 `wording` 只放非空定稿，要求成对定稿时两框同填。自由页 `pageMode=svg-native`、`layoutRef=null`，新增对象用唯一 `newIds` 和 `box=[x,y,w,h]`。混合底图省略 `backgroundRef`。
4. `assetPlan` 写 `mainSource` 与 `purpose`。沿用原件用 `native`，自绘用 `editable`，指定照片用 `registered`，授权新插画用 `generated`；后两者在蓝图同级字段 `assetNeeds` 用字符串数组写来源与用途。

确认 `design_saved`，按页交接 `blueprintRevisions`、可用的 `handoff` 和风险。缺页、原框冲突或未保存时先核对该页约束，不能用旧修订写页；仍冲突则交主管。
