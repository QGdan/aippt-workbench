---
name: ppt-outline-finalize
description: 检查大纲是否覆盖用户明确要求、页数和逻辑是否一致、重要来源是否保留。仅整理真实存在的问题，不新增固定审核门槛、质量分数或人工签字。生成PPT时使用用户当前看到的那一版大纲，明确保留页序、标题和要点，不重新策划一套不同内容。
---

# 大纲整理

检查大纲是否覆盖用户明确要求、页数和逻辑是否一致、重要来源是否保留。仅整理真实存在的问题，不新增固定审核门槛、质量分数或人工签字。生成PPT时使用用户当前看到的那一版大纲，明确保留页序、标题和要点，不重新策划一套不同内容。

检查标题能否说明页面信息，页序是否形成因果或叙事，重点是否遗漏、重复或违背材料。以用户最近保存的逐页内容为准，保留讲稿和来源。返回可供制作的完整内容对象；不增加确认表或人工审批。

## 输入与输出

读取当前阶段的资料、文稿或用户要求；仅调用已注册工具：save_outline, generate_outline。结果由工具产物和当前版本确定。

## 方法出处

改编自PPT-master固定提交 ecc5263，MIT许可；以下文件只在需要具体方法细节时参考，不继承其整套门禁或执行顺序。

- [references/plan-core.md](../upstream/ppt-master/references/plan-core.md)
- [references/executor-base.md](../upstream/ppt-master/references/executor-base.md)
