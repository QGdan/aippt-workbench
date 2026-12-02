> 历史与兼容接口记录。当前产品流程和范围以 [交付说明](../../交付说明.md) 及 [技术文档](../../AIPPT智能体技术实现文档.md) 为准。以下旧界面或人工审核步骤不作为当前使用要求。

当前交付版使用 presentation@6，新增可选 deck-vision@1；驱动器、执行器和已有冻结方法兼容。带来源记忆、人工协作和请求账本见 [1.0交付实现](final-delivery.md)。

# Skill 驱动 Agent 的接入部件

日期：2026-11-30。已预留并验证可选执行路径，任务页可选择已注册工作流并查看实际技能记录；默认仍按目标执行。这里的 skill 属于项目运行时，不会自动安装或调用 Codex 的个人技能。

## 分层与职责

```mermaid
flowchart LR
    W[工作流：目标、阶段、可用技能] --> A[驱动 Agent：决定下一步]
    S[Skill：执行方法、工具范围] --> A
    A -->|SkillInvocation| R[SkillRuntime：解析与范围校验]
    R --> T[注册工具：参数验证、执行]
    T --> P[现有制作与发布服务]
    P -->|结果、修订、产物| A
```

驱动 Agent 负责决策，宿主循环负责保存、执行和恢复。工作流描述阶段目标及该阶段可使用的 skill；阶段顺序是指引，可以跳过、返回或直接进入交付，不是固定审批流程。skill 给出方法和工具范围，一次调用只执行一个工具，驱动 Agent 根据观察结果决定下一次调用。

| 部件 | 当前接口与实现 |
| --- | --- |
| 驱动器 | [drivers.py](../src/pptflow/agent/drivers.py)：`DecisionDriver.decide(context, output_schema, directory)`；当前实现为 `ModelDecisionDriver` |
| 宿主循环 | [goal.py](../src/pptflow/agent/goal.py)：`run_goal(..., driver=None)`，共用轮数限制、步骤保存和完成校验 |
| 工作流与 skill | [skills.py](../src/pptflow/agent/skills.py)：`WorkflowSpec`、`SkillSpec`、`SkillBundle`、`SkillInvocation` 和 `SkillRuntime` |
| 工具层 | [tools.py](../src/pptflow/agent/tools.py)：`TOOLS` 注册表、参数模型、`ToolContext` 与唯一分发入口 `execute` |
| 持久化 | [workbench.py](../src/pptflow/agent/workbench.py)、[store.py](../src/pptflow/agent/store.py)：请求快照、已执行步骤与项目发布恢复 |

## 内置参考工作流

[presentation@4](../agent-skills/workflows/presentation-v4.json) 提供六个可选阶段：

| 阶段 | Skill | 可调用工具 |
| --- | --- | --- |
| draft | [deck-compose@1](../agent-skills/deck-compose/SKILL.md) | `read_slide`、`create_deck` |
| refine | [deck-revise@1](../agent-skills/deck-revise/SKILL.md) | `read_slide`、`revise_slide` |
| deliver | [deck-deliver@1](../agent-skills/deck-deliver/SKILL.md) | `build_preview` |
| check | [deck-inspect@1](../agent-skills/deck-inspect/SKILL.md) | `inspect_build` |
| export | [deck-export@1](../agent-skills/deck-export/SKILL.md) | `render_office` |
| visual | [deck-image@1](../agent-skills/deck-image/SKILL.md) | `read_slide`、`generate_image` |

每个 skill 包含 `skill.json` 和 `SKILL.md`。前者声明 ID、整数版本、说明与工具列表，后者提供执行方法。加载时二者合并为 `SkillSpec`。脚本和代码块不会被解析为可执行命令，也不会动态导入任意模块。

工作流和 skill 通过代码中的 `WORKFLOWS`、`SKILLS` 显式注册。API 接受 `presentation@4` 这样的版本引用，文件路径由宿主确定。当前没有技能市场、上传安装或文件夹自动扫描。

## 可选 API 路径

仍使用 `POST /api/agent`，增加可选 `workflowRef`：

```json
{
  "goal": "精简第 2 页的文字，保留事实，并更新 PPTX 与预览。",
  "mode": "improve",
  "workflowRef": "presentation@4"
}
```

请求继续使用原工作台的 `X-Pptflow`、`X-Project-Token` 和 `X-Request-ID`，项目路由同样适用。不传 `workflowRef` 时维持原有目标决策及输出 Schema，兼容已有任务和模型请求记录。网页「任务 → 执行方式」可选择工作流，默认值为「按目标执行」。提交前可展开「查看工作流与可用技能」，查看技能和工具范围。

## 工作台与只读接口

| 接口 | 返回内容 |
| --- | --- |
| `GET /api/agent/workflows` | 已注册工作流的引用、标题、阶段目标、技能说明和工具名称，不返回方法全文、模型配置或路径 |
| `GET /api/agent/runs/<id>/trace` | 任务要求、冻结工作流摘要、实际决策对应的技能与工具、执行状态、错误说明和构建 ID |

两个接口都支持项目路由。轨迹读取先验证任务属于当前项目，并核对保存的请求摘要；不存在的任务返回 404，任务快照冲突返回 409。读取不触发模型或修改任务状态。轨迹的动作状态来自持久化决策与工具观察；只有决策、尚无工具结果时显示执行中或中断，不能显示已完成。

当前任务可展开「查看执行详情」，最近任务展开后可查看同样的技能和工具记录，并下载本次 PPTX。读取使用提交时冻结的工作流摘要，不加载当前最新工作流覆盖历史。历史记录代表当时的执行结果，下载时仍由已有产物接口校验文件摘要。源码见 [inspection.py](../src/pptflow/agent/inspection.py)。

选择工作流后，驱动器收到冻结的工作流、skill 方法、工具参数 Schema、当前文稿与执行历史。一次决策示例：

```json
{
  "reason": "按页面精修方法压缩第二页文字。",
  "action": {
    "tool": "invoke_skill",
    "stageId": "refine",
    "skillRef": "deck-revise@1",
    "action": {
      "tool": "revise_slide",
      "slideId": "实际的页面ID",
      "instruction": "缩短正文并突出本页结论，保留事实与来源。"
    }
  }
}
```

`finish` 和 `ask_user` 是宿主控制动作，不属于 skill 工具。驱动器不能通过 skill 绕过“当前修订已有成功构建”的完成条件。

`ask_user` 现支持等待补充后继续原任务。回答进入 history 的 `answered` 观察，保留原 SkillBundle 和任务范围；驱动器据此选择下一步，不需要为对话另建执行器。接口和恢复语义见 [原任务续接](task-dialog.md)。

暂停与取消由宿主在共用执行边界处理，不通过 skill 发出额外模型指令。已进入的步骤保存后再停止；继续复用原 Skill 和结果，见 [任务控制](task-controls.md)。

## 范围与恢复

有效工具范围取以下条件的交集：工作流阶段开放的 skill、该 skill 声明的工具、用户任务的操作模式，以及业务服务本身的验证。`deck-compose` 不能使 improve 任务获得整稿替换权限；skill 不能扩大页面修改、事实保护、项目版本或文件路径范围。无效调用返回工具观察，驱动器可以调整下一步。

提交时将完整 `SkillBundle` 写入任务 `request.json`，包含工作流、skill 版本、方法全文和工具列表，并记录 `decisionDriver: json-skills-v1`。沿用请求文件摘要校验；恢复使用保存的快照，不重新加载最新的 SKILL.md。因此更新本机 skill 不会改变已有任务的方法。修改方法或工具范围时，应增加 skill 版本并更新注册引用。

每轮仍保存在 `ai-runs/<id>/turn-NN/`；`decision/decision.json` 是宿主验证后的决策，默认模型适配器另外保留原请求与响应。Skill 引用与参数可在决策和历史中追溯，任务事件记录 `agent.skill`。实际写入继续使用原有 `_step`、项目锁、版本检查和提交日志，不另设发布通道。

## 后续驱动 Agent 如何接入

实现 `DecisionDriver` 接口，并在可信后端组装宿主循环时传入：

```python
run_goal(bench, job, request, metadata, catalog, key_for, driver=my_workflow_driver)
```

驱动器的 `decide` 接收上下文、目标输出 Schema 和本轮记录目录，返回一个 JSON 对象。新任务选用工作流时返回 `ImageSkillDecision`，普通目标模式返回 `ImageDecision`；旧任务继续使用 v1/v2/v3 决策，始终以宿主提供的 output_schema 为准。宿主统一校验并执行返回动作；驱动器只做决策，不直接改文件或调用业务工具。宿主会保存规范化决策，驱动器无需伪造模型专用的 output.json。

驱动器自身的远程调用应按传入目录保存请求与响应，并复用已取得的结果，避免恢复时重复计费；可沿用 `providers/text.py` 的适配器。非默认驱动器需要宿主在重启后重新装配同一版本，当前不会自动序列化 Python 对象或按模型输出加载驱动类。`json-skills-v1` 是已接通的参考适配器标识，自定义驱动的版本注册和部署由后续实现。

扩展路径：新增 skill 方法和清单 → 在可信目录注册版本 → 在工作流阶段引用 → 驱动器选择 `SkillInvocation`。新增业务工具则需要在 `tools.py` 定义参数、处理函数并登记注册表，保留原有服务和任务执行语义。

新增结构检查经可选 check 阶段调用，报告进入同一观察与轨迹，修复继续复用页面精修或编译交付；见 [检查说明](agent-quality.md)。目录只展示当前 v5，旧 v1/v2/v3/v4 仍可明确引用并恢复。生图使用独立模型和冻结配置，经 visual 阶段按需生成与放置插图，见 [接入说明](agent-images.md)。新增 export 阶段按交付要求导出实际 PDF，方法与恢复见 [Office 导出](agent-office.md)。后续修改沿用父任务冻结方法，不自动升级 Skill。

## 验证和本轮边界

[定向测试](../tests/test_agent_skills.py)覆盖可选 skill 改稿与真实编译、冻结方法恢复且不重复发布、阶段/skill/任务范围交集、无效调用观察、未知引用拒绝和独立驱动适配器。当前默认工具决策 Schema 保持兼容。

SK01 基线通过 24 项相关测试，HTTP/浏览器使用本机模型夹具共 13 次调用，实际验证默认入口与可选 skill 路径。并发检查中复现并修复 Windows 读句柄短暂占用时的原子替换失败，仅有限重试本地替换，不重发模型请求。

SK01 预留驱动接口并提供可运行参考路径，记录见 [执行部件验证](../../experiments/agent-skill-foundation-20261129/README.md)。SK02 将选择器和轨迹接到工作台，通过 8 项相关测试、实际浏览器制作与重启记录检查，并完成任务页四种屏宽和深色主题核对，见 [网页验证](../../experiments/agent-skill-workbench-20261129/README.md)。

网页默认模式仍按目标执行，已接通等待补充时的问答续接；完成后的 [关联修改轮次](task-followups.md) 已接通，沿用父任务冻结的方法，决策上下文包含此前要求、问答与公开摘要；新轮次使用当前模型和文稿。前轮有限预览与按需找回见 [历史说明](conversation-history.md)。语义记忆汇总、外部工作流引擎、第三方技能安装和多 Agent 调度尚未接入。模型仍使用兼容接口 JSON 输出及程序校验。
