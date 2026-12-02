---
name: ppt-data-express
description: 数值决定图形长度、位置和比例，不能凭审美修改数值。表格适合行列交叉可定位的信息。单位、时间、来源应与实际数据一致；示例数据明确标记为示例。优先原生图表和可编辑表格，避免不必要的图片化。只在内容需要时调用本方法。
---

# 图表与表格

数值决定图形长度、位置和比例，不能凭审美修改数值。表格适合行列交叉可定位的信息。单位、时间、来源应与实际数据一致；示例数据明确标记为示例。优先原生图表和可编辑表格，避免不必要的图片化。只在内容需要时调用本方法。

先明确类别、系列、单位、时间范围和基线，再选择柱形或折线图。比较图保持一致尺度，不凭视觉估算数据。表格按内容确定列宽，保留必要表头和注释。不得把示例数据包装成事实；手改共享图表数据会影响关联页面。

## 输入与输出

读取当前阶段的资料、文稿或用户要求；仅调用已注册工具：create_deck, inspect_build。结果由工具产物和当前版本确定。

## 方法出处

改编自PPT-master固定提交 ecc5263，MIT许可；以下文件只在需要具体方法细节时参考，不继承其整套门禁或执行顺序。

- [references/executor-chart.md](../upstream/ppt-master/references/executor-chart.md)
- [references/executor-table.md](../upstream/ppt-master/references/executor-table.md)
- [references/native-data-interface.md](../upstream/ppt-master/references/native-data-interface.md)
