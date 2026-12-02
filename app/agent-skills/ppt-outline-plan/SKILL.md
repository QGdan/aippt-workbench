---
name: ppt-outline-plan
description: 输出可直接制作的逐页大纲：标题、页面目标、3至6个必要要点、可选视觉建议、讲稿提示、资料来源。页数和重点遵循用户要求。标题清楚表达本页意思，内容不重复；封面和结尾也应服务叙事。不在本阶段硬编码像素坐标，不生成整套PPT。
---

# 逐页大纲

输出可直接制作的逐页大纲：标题、页面目标、3至6个必要要点、可选视觉建议、讲稿提示、资料来源。页数和重点遵循用户要求。标题清楚表达本页意思，内容不重复；封面和结尾也应服务叙事。不在本阶段硬编码像素坐标，不生成整套PPT。

每页有独立表达目的和可直接制作的要点；数字与事实绑定来源ID，推断和设想明确标识。区分数量比较、流程、并列关系和单元格事实，给出相应视觉建议。页数服从用户，讲述密度与总时长一致；不机械套目录/痛点/总结模板。

## 输入与输出

读取当前阶段的资料、文稿或用户要求；仅调用已注册工具：generate_outline。结果由工具产物和当前版本确定。

## 方法出处

改编自PPT-master固定提交 ecc5263，MIT许可；以下文件只在需要具体方法细节时参考，不继承其整套门禁或执行顺序。

- [references/plan-core.md](../upstream/ppt-master/references/plan-core.md)
- [references/strategist.md](../upstream/ppt-master/references/strategist.md)
- [references/executor-notes.md](../upstream/ppt-master/references/executor-notes.md)
