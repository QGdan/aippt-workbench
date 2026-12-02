---
name: ppt-art-director
description: 建立整稿视觉计划，选择上游视觉方法、模板参考和素材。
---

# 整体设计

先设计整套演示的视觉语言和节奏，再决定逐页构图。颜色、字体、构图不局限于原平台的三套主题；用户明确选色时继承其意图。根据内容选择上游视觉风格、结构模板和图形方法，模板作为可编辑设计基础。建立逐页visualBlueprint、内容关系、视觉焦点和需要的图片。普通形状不能替代一切视觉表达，也不要为丰富而虚构数据或塞入图片。完整参考由制作适配器按实际页面加载。

## 按需参考

- app/vendor/ppt-master/references/strategist-template.md
- app/vendor/ppt-master/references/native-shape-authoring.md
- app/vendor/ppt-master/references/executor-image.md

上游参考、模板和脚本保留完整版本，执行时由适配器按页加载；文件列为来源不代表工具已经执行。

## 真实模板与原生工具

模板在当前工作流中作为实际PowerPoint母版、版式与槽位执行。选择适合页面任务的上游原型，保留其固定层和槽位身份；正文、图片、图表和图形由页面实际内容承载。制作适配器解析nativeObjects请求，调用官方预设形状助手、真实图标文件及数据绑定的图表/表格生成，再通过官方原生对象导出。不能虚构数据集、图标路径或声称未执行的工具。精修时保持当前模板契约，可在槽位内重设计。动画和旁白不进入本轮流程。
