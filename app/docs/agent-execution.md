> 历史与兼容接口记录。当前产品流程和范围以 [交付说明](../../交付说明.md) 及 [技术文档](../../AIPPT智能体技术实现文档.md) 为准。以下旧界面或人工审核步骤不作为当前使用要求。

历史源码与已提交报告可查 [Git 历史](../../archive/HISTORY.md)；旧本地测试二进制已清理，本页历史路径不作为恢复或操作入口。

# 智能体目标执行与持久化 AG01–AG05c、AG03d

日期：2026-11-30。AG01、AG02 基础制作闭环、AG03a 补充续接、AG03b 暂停取消和 AG03c 关联修改轮次及 AG04a 结构检查及 AG04b 按需 PDF 导出及 AG05a 独立生图适配已实现。网页主智能体通过 JSON 决策选择已有业务工具，共用任务恢复、版本检查和发布机制。

## 目标执行

「任务 → 交给智能体」接受自然语言目标，默认完善现有文稿，也可明确选择重新制作整稿。「AI 生成」提交主题与受众后，使用同一主循环制作初稿。无需逐步确认；框选改稿仍可使用原有的建议预览与应用入口。

`POST /api/agent` 接受 `GoalRequest`：`goal`（1–2500 字）、`mode`（`improve` / `create`）、可选 `brief`、`maxTurns`（默认 8，范围 2–12）、`maxModelRequests`（默认16）、`maxActiveSeconds`（默认1800）、`visualReview`（默认false）、`workflowRef` 和 `output`（默认 pptx，可选 pptx_pdf）。提交仍需工作台请求头、当前项目 token 与请求 ID。新任务固定 toolsetVersion: 6，默认使用 `VisualDecision`；显式选择已注册工作流时，使用 `VisualSkillDecision` 经 skill 调用工具。旧任务继续使用原 v1–v5 决策类型与提示。两者都采用带辨别字段的 Pydantic 联合类型，拒绝额外字段和未注册工具。

Skill 驱动的接口、方法包和冻结快照已预留，当前参考工作流为 `presentation@6`。任务页支持选择工作流、预览可用技能与查看实际执行轨迹，默认仍按目标执行。后续驱动 Agent 可通过 `DecisionDriver` 替换决策实现，详见 [Skill 接入文档](skill-driven-agent.md)。

新任务固定 decisionContextVersion: 3，明确要求输出一个符合 outputSchema 的 JSON 对象，同时保持原生 JSON mode 与本地参数校验。v1 只精简目录，没有该明确指令；旧记录不改写。该缺失已通过同一网页连接的单因素对照定位并修复，七轮真实业务验证见 根因与结果（归档原路径：`experiments/provider-compatibility-20261130/README.md`）。

| 工具 | 行为 |
| --- | --- |
| `review_slide` | 按需检查指定页实际 Office 图像，保存绑定版本和图像哈希的模型意见 |
| `read_conversation` | 按轮读取当前任务冻结的此前要求、摘要和分页问答 |
| `read_slide` | 读取指定页面的完整对象 |
| `create_deck` | 使用当前材料和布局制作、发布整稿；仅 create 模式允许 |
| `revise_slide` | 在指定页的整页选区内生成并应用补丁，复用对象与事实保护 |
| `build_preview` | 编译当前文稿为可编辑 PPTX 并生成网页预览 |
| `inspect_build` | 按目标检查声明容量、最近构建与原生包；定位明确问题，不运行 Office 或视觉审核 |
| `render_office` | 按需准备当前 PPTX，导出实际 PDF 与 PNG，核对来源与已记录的 Office 文字边界 |
| `generate_image` | 按目标生成插图，在指定页新增或替换独立图片；使用独立生图配置与凭据 |
| `finish` | 结束并返回结果；程序核对当前修订确有成功构建与预览 |
| `ask_user` | 等待必要信息，保留当前产物；用户在原任务内补充后继续 |

每轮根据目标、文稿概览、来源摘要和先前工具结果选择一个行动。没有固定工具顺序。规划工具读取已注册资料的完整解析结果；概览仅包含前 6 份文档的短摘要。单页工具可以读取完整页面。现阶段不提供任意文件读取、shell、联网研究工具。生图适配限定为同步 base64 位图接口，gpt168.app 的 gpt-image-2.6 已完成单张真实生成与独立对象编译，见 接入实测（归档原路径：`experiments/agent-live-models-20261130/README.md`）。PDF 可由 Agent 按需导出，原工作台导出入口保留。

每轮上下文、模型决策、候选、发布及观察结果分别保存，路径为 `ai-runs/<id>/turn-NN/`。恢复复用已保存结果，已发布修订不会重复应用。完成时校验构建与当前项目 token 一致；观察记录保存 PPTX 和预览摘要，文件变化会触发冲突。编译、范围和内容校验错误可以作为下一轮观察；凭据、项目冲突和结果未知的模型请求沿用原有恢复语义。

默认首轮最多 8 次行动；每次一次决策，制作、改稿或生图工具最多另调用一次对应模型，因此首轮最多 16 个逻辑模型请求，HTTP 重试仍受主模型 `maxAttempts` 限制。该限制不是费用或 token 预算。达到上限会保留产物并标记需要处理，不伪报完成；用户可点击「继续推进」在同一任务增加 8 次行动，后续请求按累计额度继续，已有模型结果与修订复用。`ask_user` 支持原任务内补充与续接，回答和暂停不重置额度；完成后的新要求通过 [关联修改轮次](task-followups.md) 新建任务，默认 8 次行动；前轮历史预览与按需找回已接通，见 [历史说明](conversation-history.md)；带来源记忆、真实页图视觉意见、人工改稿接续及请求账本已完成，见 [1.0 交付实现](../../交付说明.md)。

任务在 `waiting_input` 时结束执行线程，任务详情可填写「补充并继续」。回答与 running 状态在同一事务中保存，恢复沿用原工作流并复用已完成步骤；完整接口、去重与人工修改边界见 [补充与续接说明](task-dialog.md)。

任务支持在安全步骤边界暂停和取消。当前已进入操作先保存结果，控制意图再阻止后续执行；暂停可继续，取消保留文件且不再恢复，见 [控制说明](task-controls.md)。

[结构检查](agent-quality.md)可选执行。Agent 通过现有单页修订和编译工具处理明确问题后复检，报告保存到步骤目录。检查本身不发布正式审计，也不新增固定顺序或审批。

当前模型适配继续采用兼容接口的 JSON 输出与程序验证，不宣称原生 function calling 或服务端严格 Schema 保证。完成判断验证文件和版本；内容是否充分满足用户意图仍取决于模型与用户检查。

按需导出见 [Office 说明](agent-office.md)。交付要求为 pptx_pdf 时，必须取得当前最终版本的实际 PDF；同版有效产物可复用，导出成功但记录未完成时恢复不重复启动 Office。环境忙时保留进度，继续操作沿用原边界。

生图调用、图片文件与单页发布分别保存，成功响应和已提交修订可恢复而不重复生成。图片凭据问题引导至独立设置，主模型不会被误标失败。当前协议和未覆盖能力见 [生图说明](agent-images.md)。

## 已实现

- SQLite 保存任务、已完成步骤、增量事件、修改建议和非敏感设置。
- 服务重启后识别中断任务，工作台提供继续入口。
- 修订已发布而编译失败时，恢复复用发布结果，不重复增加文稿修订。
- 规划与框选修改的模型结果可以复用；修改建议连同原选区持久化。
- 请求 ID 去重、项目版本检查、跨进程项目锁与桌面会话 Office 互斥。
- 项目规格与修订文件采用提交意图保存，进程退出后对账补全。
- 主模型和生图模型分别配置；非敏感参数和界面外观保存在本机，密钥仅在内存中。

用户可自由进入各个工作区。执行记录用于查看实际进度，运行时不设置固定的逐步审批。

## 代码与数据

| 代码 | 责任 |
| --- | --- |
| [agent/models.py](../src/pptflow/agent/models.py) | 已实现的 SavedTask、SavedTaskEvent 契约 |
| [agent/store.py](../src/pptflow/agent/store.py) | 运行数据库与任务、步骤、事件、建议和设置 |
| [agent/mutation.py](../src/pptflow/agent/mutation.py) | OS 锁、提交意图和文件对账 |
| [agent/workbench.py](../src/pptflow/agent/workbench.py) | 现有网页动作的持久化执行与恢复 |
| [agent/goal.py](../src/pptflow/agent/goal.py) | GoalRequest、Decision、目标循环与 skill 路由 |
| [agent/drivers.py](../src/pptflow/agent/drivers.py) | 可替换的决策驱动接口与默认模型适配器 |
| [agent/skills.py](../src/pptflow/agent/skills.py) | 工作流、skill 契约、注册加载与范围解析 |
| [agent/tools.py](../src/pptflow/agent/tools.py) | 普通模式与 skill 模式共用的工具注册及执行 |
| [agent/conversation.py](../src/pptflow/agent/conversation.py) | 后续轮次冻结的用户要求、问答与公开摘要 |
| [agent/inspection.py](../src/pptflow/agent/inspection.py) | 工作流摘要与冻结任务的只读执行轨迹 |
| [settings.py](../src/pptflow/settings.py) | 外观配置与独立生图模型会话 |
| [workbench_ai.py](../src/pptflow/workbench_ai.py) | 分离整稿候选生成和发布，复用已有选区校验 |
| [providers/text.py](../src/pptflow/providers/text.py) | 已保存响应复用、明确 HTTP 失败恢复、服务退避与结果未知时停止重发 |
| [views.js](../web/views.js) | 四个板块、设置分类和外观偏好 |

默认数据库为 `.aippt/agent.sqlite3`。任务输入和快照位于各项目 `agent-runs/<id>/`，候选继续存于 `ai-runs/<id>/`。项目提交的文件意图位于 `.pptflow/commits/<id>/`。AG01 采用项目内文件提交日志与 SQLite 执行记录配合，不宣称二者构成跨存储 ACID 事务。

`.pptflow.lock` 供产品的 CLI、网页和服务函数共享；模型请求不持有项目文件锁。发布时再次核对版本，模型生成期间出现的人工修改不会被候选覆盖。资料接入和规划保持原构建清单语义，正式审计通过才推进 `currentBuild`。

运行配置可设置 `agentStateDir`，相对配置文件解析；缺省使用项目根 `.aippt/`。同一运行数据目录只启动一个工作台服务。

人工修改后的关联接续、实际请求预算、带来源记忆与视觉意见见 [交付版实现](../../交付说明.md)。

## 当前接口

| 接口 | 用途 |
| --- | --- |
| `GET /api/agent/runs` | 当前项目最近二十次任务 |
| `GET /api/agent/runs/<id>` | 持久化任务快照 |
| `GET /api/agent/workflows` | 已注册工作流、技能与工具摘要 |
| `GET /api/agent/runs/<id>/trace` | 当前项目中该任务的冻结工作流和实际技能/工具记录 |
| `GET /api/agent/runs/<id>/events?after=N` | 序号之后的事件，每次最多一百条 |
| `POST /api/agent/runs/<id>/control` | `resume`、`reply`、`pause`、`cancel`、`extend`；支持精确恢复、回答、停止和原任务增加行动额度 |
| `POST /api/agent/runs/<id>/followups` | 已完成 Agent 任务的新要求，创建关联轮次；TaskFollowup |
| 原有 POST 操作 | 保持上传、规划、改稿、构建、导图等入口；支持 `X-Request-ID` |
| `GET /api/settings` | 外观及主模型、生图模型的非敏感状态 |
| `POST /api/settings/appearance` | 保存界面主题和强调色 |
| `POST /api/model`、`/api/model-test` | 保存主模型连接、显式测试 |
| `POST /api/model-diagnostics` | 对当前项目已保存的决策请求作指定参数对照；使用当前网页连接，不执行页面修改 |
| `POST /api/image-model` | 保存生图连接，不发出图片请求 |

以上同时适用于现有 `/p/<projectId>/` 路由。任务 ID 必须属于当前项目。继续操作不能绕过项目 token 和输入哈希验证。

服务等待时间通过错误详情的可选 `retryAt`（Unix 秒）随任务与轨迹保存。当前及历史任务的恢复按钮在等待期间显示“等待服务恢复”；刷新后仍保留，到时仅恢复按钮，不自动发出模型请求。原 PDF 关联任务真实续接与界面夹具验证见 恢复记录（归档原路径：`experiments/agent-recovery-20261130/README.md`）。

主模型已记录的 401/403、408/429 和 500/502/503/504 可明确继续，沿用冻结输入与模型配置；需要原配置对应的内存凭据。服务返回 `Retry-After` 或 JSON `retry_after` 时保存等待时间，在此之前继续不会再次发送请求。超时、连接中断等结果不明的请求仍不重发。生图恢复保持独立策略，见 [生图说明](agent-images.md)。

CLI 可查询：

```powershell
.\app\pptflow.ps1 tasks --project PROJECT
.\app\pptflow.ps1 tasks --project PROJECT --run RUN_ID --after 0
```

`agent start` CLI、真实页图模型视觉检查及请求账本已实现；实际生图已通过当前兼容服务验证。网页已支持暂停、继续和取消，目标执行通过网页或 `POST /api/agent` 发起。

## 验证与边界

[定向测试](../tests/test_agent_execution.py)覆盖真实进程退出后的提交恢复、跨进程互斥、版本冲突、发布后编译失败恢复、建议跨重启应用、未知请求不重发、明确鉴权失败换密钥重试和设置中的密钥不落盘。测试在隔离项目中执行，并真实编译 PPTX。

AG02 浏览器与测试记录（归档原路径：`experiments/agent-goal-20261129/README.md`）用本机模型夹具完成目标生成、自动改单页、真实 PPTX 编译、建议恢复、编译中断和继续；没有外部模型或 Office 调用。分区页面效果（归档原路径：`experiments/workbench-modules-20261129/README.md`）来自已有六页样稿，用户已同意沿用此布局。

AG02 基线通过 16 项目标执行与持久化测试。SK01 共用工具抽取与 skill 扩展后通过 24 项相关测试，新增工作流范围、冻结方法恢复、独立驱动接口和真实 Windows 读占用复现；当前记录（归档原路径：`experiments/agent-skill-foundation-20261129/README.md`）同时包含 HTTP 可选 skill 路径和默认网页链路。完整 Office 审计、真实外部模型效果和实际生图服务未在本轮调用。
