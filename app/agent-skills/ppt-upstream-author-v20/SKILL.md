---
name: ppt-upstream-author
description: 把设计交接落实到原件文本框与已核对的素材上，放映前能按页还原制作决定。
---

# 根据蓝图和原生对象制作

按 ppt_save_design 的交接制作。若上下文缩短或需接续，调用 ppt_context(method="handoff") 读取全稿进度，按 slideId 补读具体页。无需重放已完成的搜索和设计。必须沿用实际 blueprintRevision 和 sourceSlide。

用本 Skill 的 ppt_fill_template_page 逐页填入 texts。每个原生 shapeId 只出现一次，不留样例。分字标题按画面左右次序，短引导用读得通的一句话。动作加上对象，句子写在自然停顿处，短题不加空格。举例时让读者能找到证据。比较页的标签说明条件或变化，给观众留出自行判断的机会。只给够用的文字，讲解、时间与提问的后半句留在大纲备注。不输出供制作人员看的文案。

在 steps、comparison 和 spot 中，宿主按已绑定的对象和版式插入原始媒体。仍须填完指定文字框。不得重复插图、再画 SVG，或把原页预览当成素材。核对页数和所有保存回执后转交交付 Skill。首稿只发布一次，记录实图问题，不能自发精修或再次发布。
