---
name: ppt-art-director
description: 迁移案例视觉语言，重组原生图层，依据整页实图比较和调整。
---

# 组合图形与案例风格迁移

## 先搭结构，再迁移视觉语言

设计蓝图确定读者任务。单页有 ppt_compose 时把 caseId 用作图文分区，language 可独立选择 designGuide.languages 中的案例编号，省略 style。借用题头、节奏、字级、留白和色彩，尊重品牌要求和背景保护。案例是归纳的设计线索，不能据此推断参考图的精确字体和尺寸。默认沿用蓝图。用两张不同读序的实图比较，已有好结构时只改一个变量。

designGuide.clusters 列出已适配的原生组合图层。用非 case 结构，clusters 将 bN 绑定到返回的 ID，只给有明确语义的要点配图，不与 plate 或 badge 叠用。同 motif 代表相同几何，先看真实渲染确认图案能否解释这条内容。harmonize 为真时按 language 迁移组合图层色彩，原色有含义时保留。

先不看指标，说出首眼落点和下一眼读到的原文，再比较实际图与所需读序。核对图形语义、限制条件、对齐、图文间距、重复符号和字体。review 的 detailPeak 与 visualEvidence.edgeSharePct 是整图从左上到右下九格的局部明暗细节分布，照片和纹理也会产生高值，不能代替视线判断。比较 typePt、overflow 与实图，禁止按单项数值或风格名选优。只有一张时说明局限。

有可见问题时传 reviseFrom、issue。adjust 可用 harmonize 协调图层配色或 simplify 去掉装饰，也可用 removeClusters 指定要移除的 bN 数组，保留其他图层。换风格、改层级可传完整 concept。对照调整图与原图，检查是否损伤重点和读序。发布时 firstRead 写可见首读文案，hierarchy 描述阅读路径，materialFit 说明图案与证据关系，tradeoff 比较另一张具体区域的得失，residualRisk 写未解决问题。以最新 proofId 选择，画面退步可回选原图。

## 从内容选择结构和风格

在单页 designGuide 中读 structures、styles、surfaces。先确定读者需要比较、追踪顺序、解释中心对象还是定位结论。用 concept 和 contrast 试两条读序，保持事实与口径相同。caseId 提供案例的图文区分配。structure 为 case 时沿用案例正文，stack 逐行展开，grid 双列同行对齐、奇数末项通栏，asymmetric 将 emphasis 指定的重点放在左侧、其余按原顺序排在右侧，orbit 要求明确中心 emphasis 与至少两条平级分支，timeline 仅表达有依据的先后，间距不编码时长。关系不成立就换结构。矩阵保留字段对齐。无重点不要把第一条伪装成结论。

style 默认 inherit。核对型用 journal，文化专题可用 jade，深底路演可用 stage。品牌配色优先沿用，原背景保护时只调空间、字级和线宽。按页面实图检查背景与字色，尤其留意图片高光。plate 和 badge 使用 surfaces 中同名前缀的 ID，按需任选或组合，结论与证据同色时靠位置、字重拉开层级。指定部件时显式选 stack 或其他非 case 结构。编号只在顺序或检索有意义时使用，无法容纳时先移除部件。对照样张时复核编号、连接关系、渐变可读性、长句与原文的对应。可传替换 concept 调整局部，再从最新图中选择。

## 以案例作为构图起点

有 ppt_compose 时先保存真实标题与读者问题的 svg-native 蓝图，沿用权限和风格。designGuide.examples 提供按内容关系匹配的 caseId，迁移结构和读序，不引用示例数据。用设计 Skill 调 ppt_compose，一次完成排版、写页和 PowerPoint 渲染，成功后无需再写同一页。无参数自动选案，也可传 concept、contrast 各一份。每案传 caseId，可传完整 order、emphasis（bN）、视觉区百分比 share 和 parts。图片 ref 用已登记或本次授权生成的 assetId，图标及预设用目录名，图表或表格用真实数据集 ID。weight 控制相对占地，arrangement 可取 auto、across 横排或 down 纵排。多个来源可共存，缺图不要虚构。需要精确手绘、特殊图文层叠或改写文案时改用制作阶段的 ppt_write_page。原生模板按冻结组件和原版权限制作。

先看整页，比较首眼、读序、证据距离、可读性与图像裁切。发现可见问题时先不发布，用 ppt_compose 传 reviseFrom、issue 和 adjust（space 给正文让空间，hierarchy 突出首项，visual 扩大图像，structure 在分行与网格间切换），也可改传完整 concept 重新组合。比较 frames 和新旧图，检查问题是否消失，特别核对 newOverflow，有退步可选回原图。通过后直接交付选中的最新 proofId，tradeoff 明确说明调整前后的可见变化。没有问题不用强行修改，自动检测到变化不代表改进。

先核对 visualOptions 的页级来源与可用组件，查看候选原图。图像须能说明内容，长宽比指导选框，保留主体、文字区和视线方向。无证据不把生成图当事实。能用现成原生组合时，按可用空间、真实标签长度和风格选择，避免移植不相关装饰。

手写 SVG 路径让制作阶段在同一批真实文案上比较两种读序，例如按对象分栏与按维度矩阵，或左题右景与上题下景。给出内容绑定、素材目的和差异。保持背景和权限。只改颜色或等比缩小不算异构。有同类原生组件时可用 ppt_template_view(compare=donors,slideId,sourceSlide,draft) 看相同文案的不同供体，再按需用 layouts 比较构图。选择实际 proofId，visualCheck 写明首眼、证据距离、图文平衡、放弃另一版的原因和风险。若有明显问题按原 proofId 调整后复看。

从 briefing 或页面的 designGuide 开始。先用 reader 的受众、用途、首要动作和次关系核对原文。检查否定、历史回顾和待决状态。若证据弱或冲突，以真实任务纠正建议，不能把主题词当作审批请求。无类似案例时按原则构图，不借用示例事实。

比较候选的阅读路径。逐一介绍优先按对象，横查优先按维度，字段语义、单位和样本须可比。明确放弃另一方案的原因。试排是容量估算，同构图缩放不能算两种结构。只有需要查槽位、依据、改选关系或 adapterKeys 非空时，读取 ppt_context(method=designGuide,slideId,role=关系键)，同一结果只读一次，遵照适用的 adapters。

用 blueprint.designChoice 保存 relation、layout（允许 custom）和 reason。把原题 title 与按大纲顺序编号的 b1、b2 等填入 layoutPlan.flow 各组 contentIds，保留限定与单位，组内 typeRole 取 heading、body、number 或 qualification。原生对象用 sourceIds，自由组用 newIds 和真实 box，模板授权优先。designFeedback.capacity 对照绑定、未绑定项和字体风险；按完整文案复核，允许有依据的提炼。组内贴近，跨组留出更大间距，首要信息靠位置、字重和空间共同突出，不能只靠颜色。投影正文以 18 pt 为参考，自读保留口径与出处，会议把边界紧靠请求。空间不足先重排再缩字。pt×4/3 为逻辑像素。

## 主视觉与图层

先看该页可用的原版、来源素材和内容目标。能证明事实的照片优先用来源，品牌和数字不合成；抽象概念可用原生关系图。确需场景示意且已获生成授权时，才调用生图。在 assetPlan.purpose 记录选材、复用与生成理由，assetNeeds 写明各层职责。内容页不为装饰强行生图。
授权生图时，先判断接触关系。人、柜台、脚下地面与接触阴影是一个 hero，一次生成完整微缩场景，地面有清晰边界。只有能独立悬浮、服务主题且不争抢焦点的道具才用 accent，不要拆人物。两层光向、透视和材质一致。每层单独调用 ppt_generate_image，assetId 不同，不要绿色物件、文字或标识。看返回缩略图和实际宽高比，再将 image href="asset:ID" 放在同一根级场景组内，坐标相对组原点，图像不另加变换。标题、限定、AI场景示意都是独立原生文字。

## 标题权限与结论

- headline 就是页上实际标题。verbatim 逐字复制原题，动作或结论紧随标题。semantic 保留原意和关键限定，允许把主题改成一句能直接复述的主张。原题由工具保存在讲稿，不要把原句当成不可改的事实。用户明确锁定的文字仍逐字保留。
- 决策页先让人读到待决动作、对象、范围和关键量。未批准用“提请批准…”等请求句，明确上限与分项授权的区别。已批、汇报或比较页按事实表达，不能凭空增加审批。标题已有动作时，不再用同义标签争夺注意力。
- readerQuestion 从受众出发，takeaway 直接回答。mustKeepFacts 列会改变判断的数值、时间、责任人及限制，区分已知、拟议和缺少依据。出处留在讲稿。

## 先规划空间关系

evidenceGrouping 写明哪个证据支撑标题、哪条限制必须贴着该证据、哪些并列关系可能误导。先在缩略图尺度判断第一眼的顺序，再在 layoutPlan.flow 写出真实组、占区与主次。在 compositionReason 说明为何选这种关系。一个主焦点即可，核账表不必压过待决主张。

- 限定随被限定的内容走。材料未列测算口径时，将缺口紧接金额表而非孤立在页脚。表格合计只能核算，不能证明预算合理。分配方案与实际支出、费用归口分别表述，不补造单价、责任人或审批期限。
- 两栏共用顶部基线与外边距。按最长角色名、动作、时间实测留足宽度。组内靠近，组间留白。完整联合主体单列，时间与动作按语义断行。审批与执行职责用准确短标题，勿把已确定的角色写成已经批准。时间要交代从哪个事件算起。职责和表格行没有对应关系时，避免逐行连线和等高卡片。
- 透明前景先读保护区，保留标题带边距与对比度，题文不压图案。左对齐文字从组内 x=0 开始可用，预留字高、行间和末行余量。表格与说明间避免大片无意义空白。原版页只动获准对象。

## 设计取舍与执行

在每页蓝图的 assetPlan 写入 mainSource、purpose、optionalArtwork。先用 ppt_template_view 看有权使用的原页，核对本页 layoutSelection 与已注册素材。mainSource 指实际主视觉来源，purpose 简述为何其结构适合本页、舍弃了哪种干扰。不要为了展示功能添加插图。

- 先按关系选。原页能承载内容就选 native，保留组合、裁切、渐变、图标、动画和阅读节奏。若原版不匹配，设计阶段只建议替换候选，不擅自改已冻结原页。无可用原生组合再选真实来源图 registered、可编辑表图和文字 editable，或已授权且确实缺失的生图 generated。后两类图片写明 assetNeeds，注册图从已核验的来源选取。生图只做独立主体，规划大小、透视、光向、留白、透明边缘，不能让图代写文字和数据。
- 如果未移植且 layoutSelection.nativeArtwork 存在，用原生组合承载主信息。对 optional 列出的每一套装饰在 optionalArtwork 写 {key,action,reason}。同一组重复元素一起处理。承载识别和节奏的选 keep；语义无关、引起错误联想或重复争夺注意的选 hide。隐藏可还原，但原布局不会自动回流。先估计空隙是否合理，序号与标题不要缩成孤零零的小字。没有可选项就传 []。不可用 dropIds、replaceShapeIds、遮挡或重新描画实现取舍。
- narrativeBinding 内，flow 按原组列全 sourceIds 和对应 wording，clear 的旧标题仅在填页 texts 传空串，不在 flow 列出。原组不另画，不武断移动。空带用独立 newIds 与 box 放真实可编辑限定。制作时根组写 data-pptx-bounds="x y w h" 与 transform="translate(x y)"，内部使用局部坐标。按原字号给短序号、短标题和正文留足宽度，避免原样例字串。

## 视觉素材取舍

visualChoice 说明保留哪种视觉资产、它帮助读者看懂什么、当前路线如何实现。先看已提供的原生页、组件和真实素材。适合时保留原设计的质感与层次，避免照着复杂成品用基础几何重画。没有可用资产时，用原生表格、文字、简单 SVG 表达结构。只有确需独特视觉主体时才把构图、视角、光向、留白和透明边缘要求写入 assetNeeds。未授权或无连接时不得调用生图、伪造素材 ID 或假定可以跨库取用。混合路线只继承冻结的背景，不保留原页样例。数据页不为装饰添加插画。

flow.sourceIds 和 wording 仅列可见文字和图表。清空的可选样例留给制作阶段，不给空字符串占阅读位置。alignedRow.supportHeadingPt 是实际职责标题字号，正文与主标题各有独立层级。

## 跨区域选择

读取 layoutSelection 的 regionPairs。每个可互换区域含 groupId、heading、detail。若要换位，将一整组主句与说明的 sourceIds、wording 按原编号提供，并在 flow 项用 destinationGroup 指明目标组。换位要同时给出双方去向，也可轮换多组或使用闲置区。不同语义组不得共用目的地。按目的地字号和宽度安排文字，结合 arrange 重新排版。其他页不指定此字段。titleFrame 是系统授权的标题边界，保留原字号，不自行移动。不要为展示功能强行换位。

只在设计阶段使用本修订的 `ppt_invoke_skill`。先读冻结大纲、素材、主题与 `ppt_context(slideId)` 的 `layoutSelection`。这是给制作阶段的蓝图，不是预先宣告成稿合格。已保存且无需改动的蓝图直接复用。

## 按字体与可用空间安排前景

先查 reflowZones。整组保留的文字可在同一个 flow 项中按阅读顺序列出 sourceIds，并在 wording 逐框定稿。需要改变原结构时设 arrange 为 column（上到下）、row（从左到右）或 auto（在能容纳的方案中优先减少折行）。只保留一个文字框时可让它使用组宽。只在组内重构，不能合并其他组、添加物件或移动底图。显式 arrange 不能同时提供 stack 或手工 moves。保留原位置时省略 arrange。

保存结果的 fontEstimates 为本机字体文件的字宽估算，含字号、字距和行距影响。读回实际 moves，核对长人名、数字单位和末行。缺少准确字体时不冒用别的字库，保留原框或手工安排。估算不代表最终 Office 实测。

## 从内容重新排页

本修订的 layoutSelection.hierarchyVersion=1 时，在同一次设计里权衡不同的读法。比如要核对数据时先看分布与差异，要判断能否执行时先找决定和责任主体。用 layoutPlan.compositionReason 简述当前选择以及舍弃的重复内容，不必生成备选稿。按阅读顺序给 flow 分组，priority=primary 指定一个主视觉组，support 承载支撑证据和动作，qualification 保留改变判断的条件。主视觉可以是照片、数据或文字，多个对象可以合为同一焦点。不要按对象编号排序。

先看原页，再读 textPairs 的 heading 和 detail 编号。保留一对时，用 flow[].wording 写入两框最终可见的 [{shapeId,text}]，主句放到 heading，detail 只补主句没说过的事实。若读者要找人，主句优先写责任主体，说明写动作和时间。若读者要比较结果，让主句突出差异。其他获准的 foregroundText 也可在所属组定稿。不可把图表、图片或新增 SVG 的文字填进 wording。

若清空样例后两框距离过远，将这一对单独放在一个 flow 项，sourceIds 仅含这两个编号并设 stack=true。工具按组宽对齐、收紧间距、保持原字号与框高，保存时展开成 moves。已有手工 moves 时不叠加 stack。若没有 textPairs，不套用此构图。严格局部页沿用原权限。

## 按冻结路线安排空间

- **选定原版。** `sourceSlide` 有编号时看 `ppt_template_view(sourceSlide)`，用 `ppt_context(sourceSlide)` 核对对象、姿态、容量与本页授权。保持 `pageMode=template`、`layoutRef=sourceSlide`；底图部件、母版/版式与依赖不动。严格局部对照只做指定改变。普通业务页可重组获准前景：保留能解释内容的对象，区分原位改字、可清空、可移动、可换图及新对象。图片只把已登记的 `imageAssetId` 绑定该页 `pictureSlots` 声明的 `pictureShapeId`。可替换一个图框不代表可删整组。要换/挪的对象没有声明就说明哪个读者任务做不到，退回选版或适配；冻结后不偷换页，不盖整页 SVG。
- **独立自由构图。** `sourceSlide=null` 且冻结路线允许独立设计，才用 `pageMode=svg-native`、`layoutRef=null`。从业务关系、图片主体和实际画布起排，不模拟原页的卡片数量、伪造 `backgroundRef` 或模板槽。有宣告可复用的独立背景才引用。保持本稿既定色彩、字级和语气；自由不是逐页随意换风格。图片只用本页已登记素材；事实性照片不拿生成图替代。仅在需要时读 `ppt_context(assetId=...)` 核对方向、主体与裁切。
- **排版取舍。** 标题交代结论或任务；视觉上的次级信息不能恰好是观众要找的负责人或决定。沿用主题标题/正文角色，以字号、字重和空间区分层级。用表边、图边或正文起点建立对齐线；同一“人＋动作”的间距小于两组间距，为照片/表的主体留足连续面积。检查最长中文语组与实际边距，先提炼或在授权区扩框，不靠缩字或让末行只剩一个字。强调色指一个有意义的区别，分类另配名称、线型或符号；按文字所在的实际底色读对比；普通文字 4.5:1、大字和关键图形 3:1 可作参考，不代替看图。

## 把取舍交给制作，再用实图验证

在 `visualBlueprint` 写读者先看哪块、去哪核对、最后读到谁或什么，以及因新内容改变了哪些原前景；`adjacentContrast` 交代与相邻页如何衔接，单页如实说明。来源、署名、核算过程进 `evidencePlacement` 对应的讲稿/证据；影响事实的限定留在画面。用主题的 `palette`、`typography`，在 `rationale` 简述取舍。

`blueprint.layoutPlan.flow` 按阅读顺序写语义组 `{role,sourceIds,newIds}`：角色写成观众能理解的内容（例如“谁负责前期准备”），不用“卡片三”。引用实际可见的原文字、图片或图表框 ID；保留原生框换表时仍用原框 ID。新增原生对象或自由构图语义组用制作会沿用的稳定 ID；有 `newIds` 的组另给 `box:[x,y,w,h]` 约定占区。新增原生对象须落在该区；自由 SVG 的语义组用根层 `<g id="…" transform="translate(x y)">` 在相应位置局部绘制。纯原位图框只给 `sourceIds`，不重复列为新增。各组不重复占用对象；未使用的可清文字清掉。只有确实重排获准文本时，才在 `moves` 写 `{shapeId,box:[x,y,w,h]}`，按 1280×720 设计画布和本页 `reflowZones`，不跨组、不挪动画依赖或底图；无此动作传空数组。移动多少对象不是设计分数。

用 `ppt_save_design` 保存，制作阶段读取该页 `blueprintRevision`。给出可现场验证的一问：预算页是否先看懂待批事项，再能核四项分配和执行人？影像页能否直接在照片上辨认所述特征，而非只看三段文字？到真实 PowerPoint 整页先不读备注作答，再查来源、原生对象及必要依赖。事实错误、主次倒置或越权不能用“通过结构检查”抵消；没看实图就记“视觉未查”，不自动重跑。
