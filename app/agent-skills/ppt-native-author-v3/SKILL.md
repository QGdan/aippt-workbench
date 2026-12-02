---
name: ppt-native-author
description: 将当前大纲转成可编辑原生页面，保留逐页ID、顺序、标题和关键要点。可调用平台编译工具或独立python-pptx基础工具。图片作为独立图片，文字、形状、表格和图表保持原生；不把预览截图当成最终对象。工具返回成功后再报告实际产物。
---

# 原生制作

## 本阶段输入

保存的大纲中当前一页、主题、布局目录、相关材料与制作方法。

## 执行方法

一次只制作当前页，保留slideId、原文标题、目标、要点和已有讲稿；不在每页请求中重新规划整稿。章节和标题列表仅提供上下文。
输出可校验的单页PlanningInput：layoutId、label/footer、contentSlots、speakerNotes、durationSeconds、claimIds和素材任务。实际页序和页数由宿主合并，不能擅自增删。
文字、形状、表格和图表使用原生对象。工具create_deck由平台逐页编译，不假称在工具范围之外运行Python脚本；独立python-pptx SDK供有执行能力的外部驱动器使用。
仅使用真实登记的图片和数据。平台没有通用关系图到SVG生成器，不填虚构assetRef或conversionRef；流程可由已有原生布局表达。
来源事实保持unverified并附限定和精确locator，不自称完成事实核验。新主张使用唯一ID，与当前页绑定。
每页成功后保存内容与布局检查点。遇到网络中断停止当前请求，保留片段；完成的其他页不重做。

## 本阶段产物

一页合法PlanningInput及独立缓存。全部页面成功后合并为整稿并发布。

## 工具边界

仅调用已注册工具：create_deck。方法按本轮目标使用，不强制走完其他阶段。

## 拆分来源

- references/executor-base.md
- references/executor-structured.md

依据PPT-master固定提交ecc52633e52b010b42cc74264500d5b8aadf170b，按平台工具契约改写为本阶段独立方法。上游原文与MIT许可保留在upstream/ppt-master；不继承上游整套人工门禁。

## 制作后的实际质量闭环

按已保存视觉方向制作，保留逐页ID、主张、关键数据与限定。大纲标题相同不等于页面表达必须相同：正文、图形、数据和图片按页面任务组合。原生图形、文字、表格、图表保持可编辑，图片只承担图像本身。
create_deck与build_preview在当前工作流会编译PPTX、实际PowerPoint导图，交给视觉精修方法诊断、针对性修改并重新看图。不能因JSON合法、文件可打开或网页出现预览就声称视觉质量合格。
如果配图、数据或模板不适合当前内容，换合适的原生构图而非制造素材。每个制作请求只处理当前页，完成页缓存；精修有自己独立的诊断和返修收据，重启继续而不重生成全部初稿。

来源：references/executor-base.md、references/visual-review.md、workflows/generate-pptx.md。
