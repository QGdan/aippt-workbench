---
name: ppt-resources
description: 把每一页要呈现的物象与标记、整页和可用原生对象逐一对应，只绑定已核对的原件。
---

# 按页找版式与跨套原件

先读 ppt_context() 的大纲、任务进度及 resourcePlan。若已绑定，沿用选择。固定主模板时，原页与外套素材分开处理。

1. 每个目标页都以自己的 slideId 调用 ppt_context(method="resources",role="pages",slideId="…") 查同套替换页，不能用一次整套翻页冒充按页检索。需要画面或素材时另查 role="assets"，同样带 slideId。先看命中依据，再用 method="resourceView",role="pages" 或 "assets",text="Q…#P…" 看完整原页。相同原页只需核对一次。可并行查阅。标题、注释均是样例，确认图中实际存在所讲的对象。
2. 用户允许跨套且原图缺少所需独立对象时，按目标页调用 method="resources",role="donors",slideId="…",text="具体物象名"。此操作只读专用素材稿和通过筛选的标记页。用 resourceView 的 assets 核对完整原页。优先风格、物象与画面位置相符且 nativeChecked 的候选。用 ppt_invoke_skill(skillRef="ppt-resources@4",tool="ppt_prepare_resource",arguments={action:"inspect",slideId:"…",reference:"Q…#P…"}) 对照原页位置与 transferable。指认明确才借用，背景合成图不能拆。相同对象可共用同一份 inspect。
3. 一次调用该工具 action="bind"，reference=固定套系，pages 与 pageReasons 逐页写原页号和具体选用依据。materialRefs 只引用确有必要的整页。要移植则另传 transfers，以大纲页 ID 为键，值是 {objectKey:"inspect 中的键",mode:"steps 或 comparison 或 spot"}。移植会自动记录外套引用，避免再给该页不同的 materialRefs。只引用不会放图。
4. 替换页的 studyModes 明确支持何种示范。讲落笔步骤时选适合的 steps，讲单一变量的宽窄对照时用 comparison，借同一独立舟图，工具生成可编辑岸线，保留主模板题头。仅在相应原页明确有此模式时可用。普通 spot 需加 boxPt=[左,上,宽,高]，单位为原页磅且必须避开文字。检查绑定回执，设计阶段按实际选择交接。
