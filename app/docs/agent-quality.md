> 历史与兼容接口记录。当前产品流程和范围以 [交付说明](../../交付说明.md) 及 [技术文档](../../AIPPT智能体技术实现文档.md) 为准。以下旧界面或人工审核步骤不作为当前使用要求。

历史源码与已提交报告可查 [Git 历史](../../archive/HISTORY.md)；旧本地测试二进制已清理，本页历史路径不作为恢复或操作入口。

# 可选结构检查与局部修复 AG04a

日期：2026-11-30。Agent 增加 `inspect_build`，可按目标检查文稿的布局声明容量和最近 PPTX 的文件结构，再选择原有改单页或编译工具处理明确问题。检查不是固定必经步骤，不增加审批页面。

## 使用方式

任务目标可以写「检查当前文件，精简超出容量的标题并重新生成、复检」。默认按目标执行可直接选择检查工具；Skill 模式选择当前的「演示文稿制作与完善 · v2」，由 `deck-inspect@1` 调用检查工具。

执行详情展示检查结果、未执行项目和问题定位。容量问题包含页面及对象 ID，可「查看当前页面」；旧文稿或旧构建对应的报告标为历史检查，保留实际发现，不把旧结果当成现稿状态。普通改单页目标仍可直接修改、编译、完成。

## 实际检查范围

| 检查 | 范围与处理方式 |
| --- | --- |
| 布局声明容量 | 仅检查与当前主题、画布、页面 layoutId 和对象 ID 匹配的槽位；复用字符、显式行数、表格和图表容量规则。明确问题交给 revise_slide |
| 构建存在与版本 | 最近构建缺失或不是当前文稿时建议 build_preview |
| 冻结文件 | 核对输入、PPTX、编译元数据和冻结资源的哈希 |
| 包与对象 | 复用原生包检查：ZIP/XML、关系、页面数、对象映射、原生文字/表格、图表缓存与内嵌工作簿、绑定连线及已支持 SVG 对象 |
| 未执行项目 | Office 导图与文字测量、视觉审核和自然语言事实独立核实均记录 not_run |

容量判断使用声明规则，不测量自由对象、自动换行或实际字体渲染；未匹配对象不声称通过容量检查。当前项目仍需满足已有契约和资源验证，损坏的项目规格不属于本工具的自动恢复范围。最近构建可能是一次失败构建，工具会报告问题，而不会悄悄改查较早文件。

## 契约与持久化

[QualityReport](../schemas/QualityReport.schema.json)包含 schemaVersion、projectToken、revision、可选 buildId / pptxSha256、status、checks、issues 和成功时的 package 统计。`passed` 仅表示本次已执行项目无已知结构问题，检查范围以 checks 为准。

[QualityIssue](../schemas/QualityIssue.schema.json)包含 code、detector、severity、message、可选 slideId / elementId 及 suggestedAction。当前代码为 layout_capacity、build_missing、build_stale、build_integrity；建议动作限定为 revise_slide 或 build_preview。文件检查遇到首个包错误即返回该错误，报告不保证列出包中全部问题；修复后可复检。

每次工具调用经共用 `_step` 保存到 `ai-runs/<runId>/turn-NN/inspection/report.json`，检查本身不修改文稿、构建清单或正式审核指针；步骤日志记录报告哈希。观察为 `status: inspected` 和 `quality`，供驱动选择下一步，轨迹接口同时返回报告与 qualityCurrent。

Agent 若在同一文稿及同一构建检查出明确问题，不能直接 finish 宣称完成。它可通过现有工具局部修改或重建，再检查结果，或者请求必要补充。没有增加隐藏修复循环或额外模型请求，仍受原任务行动上限约束。

完成结果可附最近一次 quality 与 qualityCurrent。修订或重建后，旧报告仍保留但不自动成为新稿证明；主模型需根据实际目标选择复检。恢复已保存步骤时复用报告，不重复运行检查；检查后的修改继续受项目版本和事实保护约束。

## 兼容性与 Skill 版本

AG04a 的 v2 任务固定 toolsetVersion: 2，继续使用 InspectionDecision / InspectionSkillDecision；v1 任务继续使用原 Decision / SkillDecision。v3 任务的 ExportDecision / ExportSkillDecision 增加按需 Office 导出，见 [导出说明](agent-office.md)；v4 的 ImageDecision / ImageSkillDecision 新增 [独立生图适配](agent-images.md)；当前 v5 增加 [历史预览与读取](conversation-history.md)。旧任务的 Schema 与提示不自动升级。

AG04a 在 presentation@2 增加可选 check 阶段与 deck-inspect@1，已有三个方法包未改写；当前工作台目录展示包含检查、导出与插图方法的 presentation@5。`presentation@1` 仍能被明确引用并用于历史恢复，但不再作为工作台当前版本展示；它的冻结工具范围不含 inspect_build。关联修改继承父任务冻结方法，因此从旧工作流续接也不会获得新的检查 Skill；需要新版方法时从任务主表单另建任务。

[audit.inspect_structure](../src/pptflow/audit/__init__.py)由新工具与原 audit 共用。正式 audit 继续要求原有 Office、编辑回查和人工视觉记录；草稿检查不生成 review.json / visual-review.json，也不推进 currentBuild。

## 验证与后续

[7 项新增测试](../tests/test_agent_quality.py)验证真实原生对象与内嵌数据、无发布副作用、容量定位、旧构建/损坏文件、对象内容不一致、Skill 检查和复检、错误完成阻止及恢复。另验证原生构建与旧任务链路，实际记录见 本轮证据（归档原路径：`experiments/agent-inspection-20261130/README.md`）。

AG04a 当时接通结构与声明容量检查，以及已有工具上的受控修复路径，未调用外部模型或启动 Office。后续 AG04b 已拆出 Office 证据检查并接通按需导出与已记录文字边界测量；视觉模型意见和正式审核自动化仍未实施。
