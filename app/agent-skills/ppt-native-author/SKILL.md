---
name: ppt-native-author
description: 将当前大纲转成可编辑原生页面，保留逐页ID、顺序、标题和关键要点。可调用平台编译工具或独立python-pptx基础工具。图片作为独立图片，文字、形状、表格和图表保持原生；不把预览截图当成最终对象。工具返回成功后再报告实际产物。
---

# 原生制作

将当前大纲转成可编辑原生页面，保留逐页ID、顺序、标题和关键要点。可调用平台编译工具或独立python-pptx基础工具。图片作为独立图片，文字、形状、表格和图表保持原生；不把预览截图当成最终对象。工具返回成功后再报告实际产物。

当前contentOutline的页数、ID、顺序、标题与要点是制作输入；speakerNotes保留现有讲稿。每个布局的contentSlots必须完整，不能重复填写编译器管理的标题/页脚。用原生文字、形状、连线和表格；图表由真实数据集驱动。平台尚无通用SVG关系图生成器，不声称调用不存在的工具。

## 输入与输出

读取当前阶段的资料、文稿或用户要求；仅调用已注册工具：create_deck。结果由工具产物和当前版本确定。

## 方法出处

改编自PPT-master固定提交 ecc5263，MIT许可；以下文件只在需要具体方法细节时参考，不继承其整套门禁或执行顺序。

- [references/executor-base.md](../upstream/ppt-master/references/executor-base.md)
- [references/executor-structured.md](../upstream/ppt-master/references/executor-structured.md)
