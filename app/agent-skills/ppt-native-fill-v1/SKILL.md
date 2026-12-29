---
name: ppt-native-fill
description: 沿用选定原页、已定稿文字与指定图框，只填获准的剩余内容。
---

# 原版模板适配

仅填 `pageMode=template` 已选原页，不改底板、母版或未授权对象。取设计回执的 `blueprintRevisions[slideId]` 和本页 `handoff`；缺项直接读 `ppt_context(slideId=…,includeNotes=true)`，必要时用 `ppt_context(sourceSlide=…)` 查原框。核对 `layoutRef`、`sourceSlide` 和工单 `nativeConstraints`，不以目标页序猜原页号。

1. `texts` 每项为 `shapeId`（原框数字 ID）与 `text`。按 `remainingTextIds` 或原框清单扣除已在 `flow.wording` 定稿的项，每框一次，全定稿传 `[]`。按 `readingOrder` 排题文，固定底板每组都有实质内容，`ordinalOnly` 只填数字。`declared-foreground` 逐框执行 `rewrite`、`clear`（空串）或 `rewrite-or-clear`；严格限区不改区外文字。
2. 指定原照传单项 `pictureFills`，`shapeId` 取 `pictureShapeId`，`assetId` 取 `imageAssetId`；`altText` 只描述取景内可见内容。照片页不叠 SVG。已绑定的 `steps、comparison、spot、pair` 由宿主放原件，不重插。其他原页仅在明确授权时按冻结绑定填局部 `svg` 与 `nativeObjects`，不改作整页自由绘制。
3. 调 `ppt_fill_template_page`，传 `slideId、sourceSlide、blueprintRevision、explanation、texts` 和适用的绑定内容。核对 `template_page_ready`、目标页 ID 和原页号，交主管复核实际裁切与文字适配。

框号不明、标题与容量冲突或填充失败时，报告对应原页、对象和限制，不清空必填组、不改原件、不另写整页覆盖。
