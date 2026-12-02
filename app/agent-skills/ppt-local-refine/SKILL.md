---
name: ppt-local-refine
description: 读取目标页或选区后，按用户要求做最小必要改动。保留未选对象、其他页、样式体系和已有图表数据；字数、层级、位置可以按目标调整。不要为了改一句话重做整稿。修改直接应用到当前文稿，用户仍可手动编辑和撤销。
---

# 局部改稿

读取目标页或选区后，按用户要求做最小必要改动。保留未选对象、其他页、样式体系和已有图表数据；字数、层级、位置可以按目标调整。不要为了改一句话重做整稿。修改直接应用到当前文稿，用户仍可手动编辑和撤销。

先读当前页和目标对象，再按要求改文字、排版或样式。保留非目标内容及用户手改；移动后注意标题、页脚和相邻对象。框选是作用域，不是整页重做许可。输出实际支持的补丁；不要把预览图重新贴回页面。

## 输入与输出

读取当前阶段的资料、文稿或用户要求；仅调用已注册工具：read_slide, revise_slide。结果由工具产物和当前版本确定。

## 方法出处

改编自PPT-master固定提交 ecc5263，MIT许可；以下文件只在需要具体方法细节时参考，不继承其整套门禁或执行顺序。

- [workflows/edit-native-pptx.md](../upstream/ppt-master/workflows/edit-native-pptx.md)
- [workflows/generate-pptx.md](../upstream/ppt-master/workflows/generate-pptx.md)
