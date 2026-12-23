---
name: ppt-art-director
description: 按 layoutSelection 保存逐页蓝图，依据原版预览、实际文字对象和图片槽安排图文。
---

# 首稿版式设计

## 逐页设计首稿

通过 `ppt_invoke_skill` 调用本修订声明的工具。先读冻结路线、模板规则、大纲和 `ppt_context(method=workbench)`，再读 `ppt_context(slideId)` 的 `layoutSelection`。

`{sourceSlide:number|null, locked:bool, reason, notes, imageAssetId?, pictureShapeId?, textRoles?, titleGuide?}`

- `sourceSlide` 有编号就用 `pageMode=template`、`layoutRef=sourceSlide`。结合 `reason` 和 `notes` 理解版式。锁定页不得改选，`locked=false` 也沿用指定原页。
- `sourceSlide=null` 时用 `pageMode=svg-native`、`layoutRef=null`，设计同主题独立 SVG。未选模板时不虚构原页、图片槽或 `backgroundRef`。

仅模板页需要用 `ppt_template_view(sourceSlide)` 查看原版预览，用 `ppt_context(sourceSlide)` 核对实际文字对象、位置和容量。结合 `textRoles` 和 `titleGuide` 安排标题与正文，给数字、单位和限定留足空间。按模板规则保留品牌、母版和受保护对象。内容放不下时先精简措辞，仍有冲突就说明具体对象，不换页、不缩字。

有配图时用 `ppt_context(assetId=...)` 核对注册图片的比例和裁切范围。模板页只把 `imageAssetId` 配给本页 `pictureSlots` 已声明的 `pictureShapeId`，不要把背景或装饰当作图片槽。独立 SVG 的图片用 `asset:ID`。

## 蓝图与讲稿

写明视觉焦点和必保事实。不改事实，不新增未提供的信息。保留数字、正负号、单位、时间、范围和必要条件，区分实绩、计划、预测与假设。溯源、来源、署名、提示、警告、免责声明、审核与制作说明仅进对应页演讲者讲稿，交制作阶段用 `speakerNotesAppend` 追加。检查背景与图片内嵌文字，受保护内容冲突时说明原因。

在 `palette` 中定义 background、body、secondary、accent、risk，按需补充 onAccent、onRisk。在 `rationale` 说明配色依据，逐页 `visualBlueprint` 写明实际底色与前景、强调对象。遵循用户要求和原版配色，照片或渐变上按文字所在区域判断可读性。分类、趋势与风险用文字/符号冗余表达。正文和图形保持 Office 可编辑，图表绑定真实数据，标签避开连线和节点。

用 `ppt_save_design` 保存蓝图，按页读取 `blueprintRevision`。交付时以实际输出页图核对可读性，普通文字 4.5:1、大字和关键图形 3:1 仅作参考。无页图标明“视觉未查”。
