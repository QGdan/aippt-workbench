# 平台阶段 Skills

当前默认 [presentation@9](workflows/presentation-v9.json)，10个按需阶段、16个@2方法。方法与驱动器、工具解耦，不固定执行全部阶段。

每个ppt-*-v2目录包含SKILL.md完整阶段方法、skill.json工具契约、method.json输入输出索引、provenance.json拆分来源。正文说明具体判断和执行规则，不要求模型另开上游链接才能工作。固定PPT-master提交、原文和MIT许可保留在upstream/ppt-master。

设置 → 阶段Skill可以展开完整正文、输入输出、来源与工具。任务记录显示实际调用，制作中显示当前页、流响应和已缓存页；未用方法不伪造完成状态。

资料、大纲和大纲聊天按阶段注入完整方法。制作时先保存视觉布局上下文，再按页注入原生制作、讲稿及需要的数据表达方法；驱动器携带方法索引和当前相关阶段正文，避免每个决策反复携带整套长文。局部改稿注入相关改稿方法。编译、检查和Office工具返回可定位的实际产物。模板、参考重建、动画旁白三个reference-only包未接入执行。

@1方法与旧工作流仍用于历史任务快照，不能删除或原地改成@2。旧失败整稿任务可在同一任务下使用新逐页工具，独立methods.json固定实际使用的@2版本，保留旧决策及失败请求。

[接入说明](../docs/lightweight-skills.md) · [驱动接口](../docs/skill-driven-agent.md) · [模型与恢复](../docs/generation-recovery.md)
