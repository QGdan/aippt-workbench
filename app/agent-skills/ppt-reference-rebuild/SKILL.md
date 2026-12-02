---
name: ppt-reference-rebuild
description: 区分按参考图重建与保留原生文稿的局部美化。重建应分层表示文字、图片和几何，而不是仅贴整页图；美化应保留用户指定内容、页序和重点。仅在有参考材料且用户要求时使用，复杂未知对象说明保真边界。
---

# 参考页与美化方法

区分按参考图重建与保留原生文稿的局部美化。重建应分层表示文字、图片和几何，而不是仅贴整页图；美化应保留用户指定内容、页序和重点。仅在有参考材料且用户要求时使用，复杂未知对象说明保真边界。

此方法仅作参考，不在当前工作流自动执行。需相应解析与工具能力后再启用，不将建议当成完成结果。

## 输入与输出

读取当前阶段的资料、文稿或用户要求；仅调用已注册工具：create_deck, revise_slide。结果由工具产物和当前版本确定。

## 方法出处

改编自PPT-master固定提交 ecc5263，MIT许可；以下文件只在需要具体方法细节时参考，不继承其整套门禁或执行顺序。

- [workflows/profiles/image-to-pptx.md](../upstream/ppt-master/workflows/profiles/image-to-pptx.md)
- [workflows/profiles/beautify-pptx.md](../upstream/ppt-master/workflows/profiles/beautify-pptx.md)
