---
name: ppt-deliver
description: 导出PPTX/PDF，支持PowerPoint/WPS修改后继续AI改稿。
---

# 交付与桌面往返

交付真实可编辑PPTX与实际导图，明确剩余问题。复杂排版在PowerPoint/WPS自由编辑，原文件和复杂未知部件保留；导入后继续修改可映射对象。浏览器优先展示PowerPoint实际页图，内容近似预览不充当排版凭据。新工作流调用create_deck已包括制作及精修，不再重复生成整稿。

## 按需参考

- app/vendor/ppt-master/references/executor-structured.md
- app/vendor/ppt-master/references/executor-notes.md

上游参考、模板和脚本保留完整版本，执行时由适配器按页加载；文件列为来源不代表工具已经执行。

## 真实模板与原生工具

模板在当前工作流中作为实际PowerPoint母版、版式与槽位执行。选择适合页面任务的上游原型，保留其固定层和槽位身份；正文、图片、图表和图形由页面实际内容承载。制作适配器解析nativeObjects请求，调用官方预设形状助手、真实图标文件及数据绑定的图表/表格生成，再通过官方原生对象导出。不能虚构数据集、图标路径或声称未执行的工具。精修时保持当前模板契约，可在槽位内重设计。动画和旁白不进入本轮流程。

## 成套设计模板

交付记录包含实际模板包ID、资源版本与内容哈希。模板样稿仅用于风格展示，交付依据本次真实PPTX及Office导图；不能以样稿总览代替成稿质量证据。
