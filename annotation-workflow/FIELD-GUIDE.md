# 字段证据卡 · 暂存规范 v1

机器定义：[整套 JSON Schema](schemas/family.schema.json) / [原页 JSON Schema](schemas/page.schema.json) / [唯一受控词表](schemas/vocabulary.json)。两种输入各一条 JSON/行，未知字段或类型拒绝。JSON Schema 只描述结构；`annotate.py validate` 还对冻结映射、持有者、证据和跨字段逻辑做核对。枚举是内部稳定英文键，理由写中文。没有合适词但确实看清时用 `other`＋描述；不要改词表或拿 `other` 代替“看不清”。

## 共同规则

每个字段形如 `{"status":"inferred","values":["comparison"],"pages":[9],"reason":"标题下两栏分别列出方案，数据行左右对齐。"}`。这是**语法示意，不是对真实 P09 标注**。

- `observed`：直接可见，如“蓝底白字”“有三块并列文字区”。`inferred`：可由图解释的判断，如“合理用于汇报”“在比较两个方案”。两者必须有值、对应真实证据页和理由。
- `needs-review`：多解、大小不足或重要矛盾，`values=[]`，写清要复核哪里。`unobservable`：该视觉字段在此证据确实不可见，也填空数组、页号和原因。不能以“看不到”认定不存在，不许整套默认复制“未知”冲覆盖率。`UNREVIEWED`＝未工作，永远无法提交。
- 单页证据只引用本源本页；在整段图上读也必须绑定该格。整套 `evidence` 需首、末、至少一内页（如存在）；须区分开场页与代表性内页。全套风格/配色/视觉语法/字级/可见质量若给出肯定值，至少援引两张原页。可引用最多40张套级代表页，每个字段至多12张。精确页数由清单给，不由 worker 估计。
- `source_sha256` 是登记的原稿内容指纹，`sheet_sha256` 是**实际 JPEG 字节**，二者不能互换；也不是另一个索引的规范化 RGB previewHash。`crop_sha256` 单独在裁片收据标 PNG 字节；视觉记录以「原件 SHA+原页+总览段 SHA+xywh」作为证据键，整图路线无需制造 crop 哈希。模板体例/样稿文字不能当真实商业事实。
- `native.status` 只许 `not-checked / needs-original / needs-rights`，后两者须填所需字段和理由。示例：`{"status":"needs-original","requested_fields":["editable","object-path"],"reason":"业务将采用这张图，需核某数据区的实际对象与编辑方式。"}`；授权独立为 `needs-rights`＋`["usage-rights"]`。若同时有原件核验和权属需求，先记该项原生需求，并向总控单列许可待核；导出所有行始终标未获生产批准。视觉工作台**没有**“原件已核/许可已证”的写入口；须用另一路实际证据核同源原页后由维护人认证。即便 OCR 出文字 Editable，也只说明图上写了它。

## 整套十维怎么落地

| 项目规范维度 | v1 填法 / 证据边界 |
|---|---|
| scene | 使用场景的建议，而非作者原意。`report/pitch/defense/training/teaching/event/product/research` 等，必须 inferred 或待核；给具体页面线索。 |
| audience | `management/customer/reviewer/student/public` 等，同为适用性推断，不从文件夹名硬填。 |
| style | 串看首、代表内页、末页：`business/academic/editorial/traditional/minimalist/flat/festive…`；不要只说“好看”。 |
| palette | 仅可见色名、深浅、单色/多色；理由分清背景、正文、强调位置。不能从浅色截图还原主题色令牌或统一精确 RGB。 |
| canvas | 判断 `landscape/portrait/square` 或近似 16:9/4:3；本地像素框允许实测；原件物理尺寸不是此字段。 |
| visualGrammar | 标题/页脚/页码位置、网格、留白、纹理、重复品牌状图案，注明代表原页；非“母版已锁定”的证明。 |
| typography | 视觉层级、粗细、拉丁/中日韩可见字形、衬线倾向等；不得猜字体名、字号、全语种覆盖。 |
| quality | 标层级、密度、可见裁切/对比、套系连续性；指出清晰/失配在哪些页，不能据此判原生编辑性。 |
| pageRoleCoverage | 程序从全部原页首要 role 聚合 `role→[原页号]`；无法判的页归 `unresolved`，留在分母。不接受 worker 自填数组。 |
| provenance | 冻结身份＋导出时附原显示文件名、别名 ID、分段哈希/尺寸、原页数；权利一律未核，非“未知即许可”。 |

## 每个原页八组

| 项目规范维度 | 暂存规则 |
|---|---|
| role / relation | 两个字段，合计规范的一组。role 只选一个主要职责：cover/contents/section/content/narrative/comparison/process/timeline/hierarchy/relationship/data-evidence/table/case-study/image-focus/quotation/summary/conclusion/closing/other。关系如并列、对比、时序、趋势、部分整体。单凭页1位置不能替代真看；一个画有圆圈的页面不一定是流程。 |
| visualFootprint | 全图主组件位置、方向、相对对齐以 `left-image/top-title/unequal-columns/grid/stacked/…` 等表达，理由可描述大约占几成。行证据框是**整张原页在总览中的准确框**，不能充当某个组件的实际对象边框或最小字号。 |
| backgroundDependency | 只写可见依赖线索：纯色观感、连续装饰带、摄影背景、重复家族元素等。不可从视觉候选填真 `independent/same-family-only`。 |
| paletteCompatibility | 只写强调色、原色外观、图例色编码、明暗对比等线索；不认证模板可接受哪个 token。 |
| slots | `hero-image-region/heading-region/numeric-region/…` 是候选区域，看见空框可注明，**不是已声明占位符**，不填容量、单位或真实插槽 ID。 |
| objects | `photo-like/chart-like/table-like/icon-like/map-like/…` 按外观；不要捏造对象类型、路径、组或动画。 |
| qualityEvidence | 可辨主意图/细节、模糊、小字、挤压、可见样例、裁切、遮挡，结合实际页图。布局清楚而脚注看不清可同时说明；不能仅凭总览证明无文本溢出。 |
| provenance | 封装层绑定套系、原稿 SHA、原页、段号、JPEG SHA 和像素框；真实原稿未读，使用许可未核。 |

**临界例**：像表但高密度到看不到行列 → role 可能 `needs-review`，而大图在左侧这一视觉事实仍可 `observed`。颜色贯穿多个页 → 可记一致的视觉强调，不得由此断言一键换色。页图中预置样例写“增长100%” → 可记数据证据版式、样例文字可见，不转录为用户业务事实。所有“暂存通过”不等于能写入现有 `page_modules/labels`。
