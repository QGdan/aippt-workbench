---
name: ppt-svg-author
description: 将一般自由页写成可编辑文字、图形与原生图表，保持证据和限定相邻。
---

# 独立 SVG 页面制作

只写 `pageMode=svg-native` 的一般自由页。流程关系决定读序时交 `ppt-flow-diagram@1`，原版交填充方法；已选试排和已保存候选不覆盖。直接用 `ppt_context(slideId=…,includeNotes=true)` 补齐当前蓝图、`blueprintRevision`、讲稿与限定。先取得所需素材或数据回执。

1. 按 `layoutPlan.flow` 在 1280×720 SVG 上安排主证据和解释。用已安装中文字体和可编辑 `text`，按真实行宽断行。每个普通 `newIds` 项对应唯一根层 `<g id="…" transform="translate(x y)">`，原点取蓝图 `box` 左上角，内部用局部坐标。正文和图片都归入相应组。混合底图只画透明前景。
2. 图片用 `href="asset:ID"`，按核对过的比例放置。原生图表或表格用 `<g data-workbench-object="trend"/>` 这类标记，`nativeObjects` 同名项的 `id` 必须在蓝图中；填 `kind`（`chart` 或 `table`）、绝对 `box`（`x,y,w,h`）、`dataRef`（实际 `datasetId`）。图表 `chartType` 用 `line` 或 `column`。不用截图或手绘数值。
3. 调 `ppt_write_page`，传 `slideId、blueprintRevision、designExplanation、svg` 和所需 `nativeObjects`；仅补充讲稿时用 `speakerNotesAppend`。核对 `page_ready` 与页 ID，把返回的实图、字级或合同风险交主管，不宣称已发布。

修订不符时读回当前页，缺引用时交对应素材或数据方法。未获成功回执先核实已写内容，不盲目重写。

每个根层语义组声明 `data-pptx-bounds="x y width height"`，按根画布坐标填写并包住组内内容；组内图形和文字仍用局部坐标。
