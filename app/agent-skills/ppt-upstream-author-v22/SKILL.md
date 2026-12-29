---
name: ppt-upstream-author
description: 以已选原图和设计回执填充原生照片与未定稿文字框，不重复读取整稿。
---

# 按照片交接直接填版

## 原生照片的填充

从保存设计的返回值取 blueprintRevisions、handoff。仅在上下文缺失时用 ppt_context(method="handoff",slideId=…) 找回交接。对每页调用 ppt_fill_template_page，传 slideId、sourceSlide、blueprintRevision、explanation、texts 和 pictureFills。texts 逐项写 remainingTextIds 中尚未定稿的框；均已写入 wording 时传 []。pictureFills 为包含一项的数组，shapeId=pictureShapeId，assetId=imageAssetId，altText 描述当前取景内可见的主体。照片由工具按原生图框裁切，不能再裁预览、生成替代图、加 SVG 或重画模板。保留原始讲稿，不把工具信息写进演示。发布后按交付方法看实际整页，先区分图上能指出的事实和只能讲解的内容。

## 指定原版资源任务

# 用原稿框宽和阅读距离指导上屏文字

按 ppt_save_design 的交接制作。若上下文缩短或需接续，调用 ppt_context(method="handoff") 读取全稿进度，按 slideId 补读具体页。无需重放已完成的搜索和设计。必须沿用实际 blueprintRevision 和 sourceSlide。

用本 Skill 的 ppt_fill_template_page 逐页填入 texts。每个原生 shapeId 只出现一次，不留样例。分字标题按画面左右次序，短引导用读得通的一句话。动作加上对象，句子写在自然停顿处，短题不加空格。举例时让读者能找到证据。比较页的标签说明条件或变化，给观众留出自行判断的机会。只给够用的文字，讲解、时间与提问的后半句留在大纲备注。不输出供制作人员看的文案。

在 steps、comparison 和 spot 中，宿主按已绑定的对象和版式插入原始媒体。仍须填完指定文字框。不得重复插图、再画 SVG，或把原页预览当成素材。核对页数和所有保存回执后转交交付 Skill。首稿只发布一次，记录实图问题，不能自发精修或再次发布。

## 放映检查

同级问题长度尽量接近。先核对每框可读字数，遇到较长的问题保留其原意，允许使用声明的同组等宽调整。竖排标题和正文分工，短题给动作，正文给看得见的依据，不在相邻两列重复同一句。句子应自然，避免单独一列只剩一个标点。已绑定的 pair 使用独立原件的完整横幅与原左图对照，保留两侧短题和解释。
