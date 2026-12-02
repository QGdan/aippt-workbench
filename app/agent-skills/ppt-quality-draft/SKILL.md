---
name: ppt-quality-draft
description: 按具体问题检查文字截断、重叠、文件结构和图表表达，仅修复发现的问题。模型视觉意见与人工核验分开。没有要求时不强制视觉模型或正式审核；不设置固定测试数量、逐阶段审批或虚构通过结论。
---

# 制作检查

按具体问题检查文字截断、重叠、文件结构和图表表达，仅修复发现的问题。模型视觉意见与人工核验分开。没有要求时不强制视觉模型或正式审核；不设置固定测试数量、逐阶段审批或虚构通过结论。

区分声明容量、原生结构、实际文字测量与视觉判断。先修复已发现的截断、重叠或缺失资源，再构建受影响版本；不为满足检查次数反复改稿。事实来源检查与模型视觉意见不互相替代，未运行的项目不得标通过。

## 输入与输出

读取当前阶段的资料、文稿或用户要求；仅调用已注册工具：inspect_build, review_slide。结果由工具产物和当前版本确定。

## 方法出处

改编自PPT-master固定提交 ecc5263，MIT许可；以下文件只在需要具体方法细节时参考，不继承其整套门禁或执行顺序。

- [workflows/stages/visual-review.md](../upstream/ppt-master/workflows/stages/visual-review.md)
- [workflows/stages/verify-charts.md](../upstream/ppt-master/workflows/stages/verify-charts.md)
