---
name: ppt-upstream-author
description: 在同一事实和授权范围内制作结构不同的整页，依据实际预览调整。
---

# 制作可重放整页方案

仅在 ppt_write_page 提供 alternative 时使用。主方案照常给出。alternative 传另一份完整 svg、designExplanation、nativeObjects、layoutPlan、designChoice 和 visualBlueprint，沿用同一标题、观点、来源与限定。按图像实际比例安排图文，不拉伸素材。备选需切换素材时另传 assetPlan 和 assetNeeds，按 imageFit 的原始比例与 contain 尺寸检查裁切。两案可重组已授权的 asset:ID、原生图表与文字，不能借替代版改掉事实。实图出现遮挡、主次倒置或限定难读时，修改后重新提交本轮候选。保留胜者及对照，只有最新批可选。只有单案可行时如实说明。原生模板则沿用所选组件样张和文字。

## 发布前检查

使用实际列标题确定完整单位。像“预算万元”这样的列名，unit 填“万元”或省略，避免将整列名、简称或换算后的单位冒充原始单位。核对拟议值、合计及限定，保留原生表格。侧栏补充决策所需的范围或限制，勿用表格重复陈述。标题先读出待决状态，职责标题用已解析的字号和主体，检查时间参照是否可读，保持各栏正文首行齐平。

## 制作首稿

有 alignedRow 时，标题、状态及并列栏读取已保存的 wording，texts 只填未定稿对象和应清空的样例。保持同排标题、正文各自起点，正文深色由工具在授权原件上写入。不要重复金额来填空。表头标单位，分项与合计可核对。以实际图确认状态足够明显，职责栏标题语法一致，说明首行齐平，投影下小字能读。无来源的日期、责任或测算依据不补造。

## 实际对象与文字

蓝图中的 destinationGroup 已在保存时转换为最终 sourceIds、wording 和 moves。按读回的结果制作，不再交换文字。目标框中的定稿自动写入，已腾空的可清框按规则传空串。授权标题框由工具保持中心扩高，勿叠画标题。

## 使用已解析的前景位置

arrange 和 stack 在保存时展开为 moves。按当前 blueprintRevision 使用这些位置，勿再次移动、缩字或重复提交 wording。原框之外仅可使用已授权区域。照看图表、主图、正文和留白的相对面积，控制长数字与单位的断行。发布后用 ppt_view 的整页与 officeText 对照检查，分组内的越界要定位到原文字对象。首稿模式仅记录问题。

## 消费当前构图，不把设计变成口头备注

按 compositionReason 和 flow[].priority 落实主视觉、支撑信息和限定，先看主视觉是否真的突出，再按阅读顺序核对分组。文字组有 wording 时，工作台自动把已定稿文字合入 texts，不要重复填写或换回泛化标题。其余声明文字按动作填写，若全部已定稿仍传 texts=[]。自动排版已展开为 moves，检查最长一行与原字号能否放下。需要改定稿文字或几何时先更新设计，重新取该页蓝图版本。新增 SVG 组以位置、面积和字号落实层级，不能仅在解释中声明主次。必要限定保留可见，引用放讲稿。

读取本页 `blueprintRevision` 和 `blueprint.layoutPlan`。按 flow 的顺序把实际观众角色映射到 `sourceIds`（原件数字形状编号）或 `newIds`（自制内容稳定 ID）。原生数据框仍引用其原编号并绑定来源数据，不能另画。未纳入阅读流的可选原文清空；底图与未授权对象不动。若计划含 moves，由工作台按批准的文字组范围原位应用，不再手工挪一遍。增设主要内容或改变主次时先重存设计、读取新 revision 再制作。

新增内容在 flow 的 box 内；独立 SVG 语义组以根层 `<g id="..." transform="translate(x y)">` 命名并用局部坐标作图，x/y 对应计划起点；图表、表格等新原生对象的 id 和实际矩形要对应计划区域。视觉细节画在其语义组内部，无需逐笔登记。只在明确的自由页使用独立画布，不借自由设计掩盖原页。严格局部技术夹具沿用其约束。实际 Office 页图才是可读性证据。

## 按逐页选择制作首稿

通过 `ppt_invoke_skill` 调用本修订声明的工具。读 `ppt_context(method=workbench)` 和冻结主题，再从 `ppt_context(slideId)` 读取蓝图、`blueprintRevision` 与 `layoutSelection`。

`{sourceSlide:number|null, locked:bool, reason, notes, imageAssetId?, pictureShapeId?, textRoles?, titleGuide?}`

按 `reason` 和 `notes` 理解选择。写页带上当前 `blueprintRevision`，版本过期先重读。蓝图与选择冲突时交设计阶段核对，不自行改选。

- `sourceSlide` 有编号就用 `template`，即使 `locked=false` 也按该编号调用 `ppt_fill_template_page`。沿用设计阶段的原版预览，用 `ppt_context(sourceSlide)` 核实实际文字对象。结合 `textRoles`、`titleGuide` 和框内空间按实际 `shapeId` 填写未定稿的文字。保留混排、母版、品牌和受保护对象。无需显示的可清样例填空字符串。`textRoles` 可能未列全，按原页实际对象核对。`replaceShapeIds` 仅限已声明的 `replaceableShapeIds`，移除的样例组无需填字。新增 SVG 只放在 `contentBox` 内，不用整页 SVG 覆盖原版。
- 模板页可传 `pictureFills:[{shapeId,assetId}]`。`shapeId` 取本页 `pictureSlots` 已声明的 `pictureShapeId`，`assetId` 取已注册的 `imageAssetId`。用 `ppt_context(assetId=...)` 核对原图和裁切。没有有效配对就省略该参数，不猜槽位或素材 ID。
- `sourceSlide=null` 时用 `svg-native`、`layoutRef=null`，调用 `ppt_write_page` 写同主题独立 SVG。用 `asset:ID` 引用注册图片。未选模板时不虚构原页或 `backgroundRef`。

## 页面与讲稿

只改写已提供的内容，不改事实，不新增未提供的信息，不把模板样例当作业务事实。保留数字、正负号、单位、时间、范围和必要条件，区分实绩、计划、预测与假设。压缩措辞时不删限定，不把限定移入讲稿。

溯源、来源、署名、提示、警告、免责声明、审核与制作说明只进对应页演讲者讲稿，不放进页面或图片。两种写页工具都可用 `speakerNotesAppend` 追加本页缺少的说明字符串。保留大纲 `notes` 和已有讲稿，不覆盖、不重复追加，无新增则省略。

## 保持原版与编辑性

沿用 `palette` 和 `visualBlueprint` 的 background、body、secondary、accent、risk，色块文字按实际底色配对。模板沿用原有格式，SVG 用可编辑的 fill/stroke。文字和图形保持 Office 可编辑，图表和表格用真实来源单元格，分类与趋势用文字/符号冗余表达，标签避开连线与节点。

交付或精修阶段用实际输出页图核对局部底色和可读性。普通文字 4.5:1、大字和关键图形 3:1 仅作参考。无页图标明“视觉未查”。遵守 `firstDraftOnly`，首次发布后按约定停止修改，不自动重发结果未知的付费请求。
