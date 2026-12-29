# AIPPT 工作台技术流程与运行边界

当前版本：1.22.66（未打包） · 默认工作流 `presentation@85` · [版本来源](app/pyproject.toml) · [当前验收](workflow/audit-resolution-1.22.md#acceptance-1-22-66)

新建任务默认设计优先，按主证据和内容关系选版。已保存大纲支持制作前同套逐页换版与单页自由构图。资源索引只读接收已封存记录，成稿不开放任意跨套换页。指定原版任务支持按页检索和借用独立原图，专业制作指令与开发环境分开。[三库和制作交接](workflow/resource-library.md)记录实际边界。

## 运行与数据流

从根目录运行 `setup-aippt.ps1`（首次）及 `start-aippt.ps1`，打开 `http://127.0.0.1:8080/`。启动脚本经 `app/pptflow.ps1` 启动 Python 工作台，默认示例项目为 `examples/workbench`，其他项目通过 `/p/<id>/` 隔离。Python 提供 HTTP、任务、持久化和工具；浏览器由 `app/web` 提供；Node 编译原生对象；PowerPoint 负责实际导图与 PDF。需要 Python、Node、PowerShell、中文字体及相应 Office 环境。设置的主模型和生图连接保存在服务内存，重启后需要恢复，勿将密钥写入项目或测试脚本。

```mermaid
flowchart LR
 U[网页上传资料与大纲] --> L[推荐同套版式与逐页选择]
 L --> A[冻结项目、大纲、版式、路线和方法]
 A --> C[本机 Codex CLI]
 C --> B[本机 Broker 模型转发]
 C --> M[MCP: context / invoke_skill]
 M --> S[冻结 Skill 与路线权限校验]
 S --> T[内部工具: 设计、制作、检查、改稿]
 T --> O[原生导出、编译、Office 页图]
 O --> D[PPTX / PDF / 桌面往返]
 D -.用户指定改稿.-> R[目标页修改与复验]
 R --> O
 A -.收据.-> E[任务数据库与运行文件]
 T -.输入输出.-> E
 O -.产物和哈希.-> E
 E --> G[执行画布、工具流水与问题检查器]
```

资料接收支持常见文档、表格和图片；原文件、来源及解析限制留存，资料文本不作为执行指令。扫描件无可读文字时不虚构识别。大纲包含逐页目标、要点、来源和备注；保存为项目内版本，生成请求冻结所选版本。整稿设计、逐页制作及局部改稿按照项目、目标页和路线约束执行，桌面副本编辑后可导入或同步。原生模板和图像路线能力以实际工具与[路线计划](workflow/first-draft-quality-plan.md)为准，不能将方案当作已实现。

## 模板资料与制作包

| 数据与代码 | 职责与边界 |
|---|---|
| `quark-client/template-catalog.sqlite3` 与 [清点整理工具](workflow/organize-quark-templates.py) | 以快照和原件标识连接原路径、归档位置、配图、复核队列。重建读本地清单，不提交云端写入 |
| `template-index/index.sqlite3` 与 [预览索引](app/src/pptflow/template_index.py) | 文稿标识关联预览图，图片哈希关联视觉标签和像素统计。相同预览可复用分析，原件身份分别保留 |
| [原生来源](app/src/pptflow/template_sources.py)与[单页导出](app/scripts/export-template-page.ps1) | 原件目录内以套系版本、原页号和对象路径记录声明槽位。内置图与 PowerPoint 导图单独登记，未适配页不自动发布 |
| `resource-library/library.sqlite3` 与 [三库构建](workflow/build-resource-library.py) | 只登记保留稿的原页、原生对象和制作能力。来源表保留同文件别名及整稿去重映射。素材视图按可读性筛选专用组件页与模板标记页，工作台预览完整原页 |
| [图库查询](app/src/pptflow/quark_gallery.py)与[图库页面](app/web/quark-gallery.js) | 查询时合并上述信息。取色只处理缓存图并排除检测到的二维码区域。候选路径不自动作为正式配图。只有已有可用原版包能进入制作 |

[资源库查询](app/src/pptflow/resource_library.py)按原序对照同页数文稿的封面与所有内页，整套画面相似度达到 99% 且任一页不低于 95% 时合并。已封存标记按水位只读接收，同组优先保留标记明确、证据充分的原件。新任务通过 `ppt_context` 的 `resources` 查询原页引用。制作时按需取回夸克原件，核对原件摘要、包 ID、包内页和对象路径。详见[资源库数据结构](workflow/resource-library.md)。

各数据库都以本机运行目录 `.aippt/` 为默认根。私有原件、任务截图和模型密钥不放进源码。详情见[外部索引](app/docs/external-template-index.md)和[模板库设计](workflow/template-library-design.md)。

## 从已保存大纲到逐页版式

1. [templates.js](app/web/templates.js) 管理模板和路线。[outline.js](app/web/outline.js) 将 `outline`、`templateId`、`route` 发给 `POST /api/template-match`，按 `familyId`、`familyTitle`、`summary` 和 `pages` 展示同套候选。每页有 `slideId`、`selected`、`options` 和 `reason`。整稿选择 `svg-native` 时跳过推荐。
2. [match_outline](app/src/pptflow/template_match.py) 在本地按标题、页面目标、视觉建议、要点数和关联来源识别内容结构。自动模式先判断构图任务，进入原版匹配时优先选覆盖页数最多的原版包，同覆盖时比较总分。套内逐页评分对重复使用的原页适当减分。手选模板时只查该包。没有合适原页的页面采用独立 SVG。
3. 点击生成时先保存大纲。前端提交 `outlineRevision`，有手选且匹配输入仍一致时附上 `layoutFamily` 和 `layoutOverrides`。后者以 `slideId` 为键，值为原页号或 `null`。恢复推荐会移除该键。更改匹配输入会清空先前手选。
4. `presentation@25` 新建任务由 `freeze_layouts` 根据保存的大纲重新匹配，校验套系、页 ID 和候选页，拒绝失效选择。任务保存 `templatePackages` 和 `layoutSelections`。手选项标记 `locked=true`。自动模式下全部为 SVG 时不冻结原版包。历史任务继续读取各自的快照。

`ppt_context(slideId)` 返回逐页 `layoutSelection`，包含 `sourceSlide`、`locked`、`reason`、`notes`，并按需提供 `textRoles`、`titleGuide`、`imageAssetId`、`pictureShapeId`。有原页号时按原版预览和实际文字对象改写，蓝图使用 `pageMode=template` 和对应 `layoutRef`。原页号为 `null` 时使用 `pageMode=svg-native`、`layoutRef=null`。两条路径都保留数字和限定条件，不引入样例事实。

本机三个可用包中，绿金完整原件 `green-gold-report@4` 第 4、7、12 页通过[适配声明](app/template-packs/green-gold-photo.json)绑定原件和图框。`ppt_fill_template_page` 的 `pictureFills` 在这些页须提供一组 `{shapeId, assetId}`，与冻结的图框和注册图片一致，并按 `textRoles` 填写全部文字对象。绿金独立第 7 页只换字，蓝金扬帆保留 8 个适配页。详见[原版能力](app/docs/template-packs.md#三个可用原版包)。

## 驱动、Skill 与工具权限

`presentation@85` 新建首稿通过 [orchestration.py](app/src/pptflow/agent/orchestration.py) 执行。主管 `ppt-supervisor@2` 只返回编排、取舍和质检结构，美术指导 `ppt-deck-director@3` 只返回视觉规范。共享[设计合同](app/src/pptflow/agent/deck_contract.py)取自冻结主题与整稿设计方向；[代表页](app/src/pptflow/agent/representative_page.py)独立试排，不改正式项目。[chapter_session.py](app/src/pptflow/agent/chapter_session.py) 为资源与章节分配独立工作区、会话和 MCP 工具。旧版本、非首稿和编辑沿用既有驱动。详见[执行工作流](workflow/agent-development-workflow.md)。

首稿执行会话的制作指令以 [production-v85.md](app/agent-skills/workflows/production-v85.md) 为受信任来源。创建任务时冻结指令和适用方法，每次向制作模型转发时单独写入一条 developer 消息。工程开发说明不进入制作会话，用户资料与样例保留原角色。具体注入、原图交接与读回路径见[资源库工作流](workflow/resource-library.md#指定原版任务的制作指令与三库交接)。

新任务由 `agent/workbench.py` 冻结任务上下文，`agent/codex_driver.py` 启动本机 Codex CLI；隔离 `CODEX_HOME`，使用只读沙箱及不交互审批参数。临时本机 Broker 转发工作台内存模型连接并记录供应商请求、响应和用量；MCP 通过 `python -m pptflow mcp` 的 stdio 会话连接 Broker，绑定任务和项目。章节 MCP 公开 `ppt_context`、`ppt_skill_help`、`ppt_invoke_skill`；帮助读取本章冻结方法，执行入口校验冻结 Skill、模式、路线及工具授权，再派发内部工具。内部工具不等于公开 MCP 目录。旧原生驱动已冻结在 [frozen/native-agent-1.16.0](frozen/native-agent-1.16.0/README.md)，历史记录可读取，不作为当前在线驱动。

| 阶段 | 注册方法 | 主要内部权限或作用 |
| --- | --- | --- |
| planning | `ppt-material-intake@3`、`ppt-content-plan@4`、`ppt-outline-dialog@3` | 资料与大纲规划；注册存在不证明本次实际调用 |
| design | `ppt-deck-director@3`、`ppt-resources@7`、`ppt-art-director@58`、`ppt-chapter-layout@2`、`ppt-brief-layout@1`、`ppt-page-gallery@1` | 检索、原件核对与绑定、原页读取、保存蓝图，按路线开放生图或构图 |
| production | `ppt-upstream-author@23`、`ppt-svg-author@1`、`ppt-flow-diagram@2`、`ppt-data-bind@1`、`ppt-asset-create@1`、`ppt-native-fill@2` | `ppt_map_data`、`ppt_write_page`、`ppt_fill_template_page`、`ppt_generate_image`，只读 `ppt_context` |
| refinement | `ppt-deck-editor@6` | 上下文、补丁、逐页制作、模板填充、查看和检查 |
| delivery | `ppt-supervisor@2`、`ppt-deliver@12` | 发布、查看、检查、记录审核 |

新任务使用首稿风格合同 6，无模板新建任务使用上下文合同 4。无模板时通过 `ppt_context(method=workbench)` 按需读取制作规则，跳过空模板目录。`ppt-content-plan@4` 未声明 `mcpTools`。各阶段的注册信息见 [presentation@85](app/agent-skills/workflows/presentation-v85.json)。

### 观众页面与演讲者讲稿

大纲 `notes` 保存原讲稿。提示、警告、免责声明、来源、署名、编号、溯源信息、审核与制作说明写入对应页演讲者讲稿。页面保留主体、时间、单位、比较基准及判断成立的条件。图表区分实绩与预测，假设场景不能写成已经发生的事件。设计蓝图将可见文案与讲稿分开，选用干净的背景和素材。

`ppt_write_page` 和 `ppt_fill_template_page` 接受可选字符串 `speakerNotesAppend`，将新增内容追加到原讲稿末尾。已有内容不重复传入，无新增内容时省略该字段。

同一图片出现两个引用时，先判断是否指向同一来源。同源时合并为一个引用，冲突时拒绝处理，避免任意选择素材。

### 工具调用与证据

实际可用集合会按模式和路线收缩，以冻结注册表与运行时校验为准。Skill 冻结、备载、请求、加载、显式调用是不同证据；只有相应成功调用事件才能证明调用，不得由注册或加载推断。详见 [Codex 驱动](app/docs/codex-driver.md)及[执行记录](app/docs/generation-records.md)。旧修订仍有历史和测试引用，保留以兼容冻结方法。

内部工具沿用既有制作服务：数据映射读取真实来源；原生页面或模板填充输出编辑对象；发布按路线导出和导入 PPTX，编译并预览，实际导图依赖 Office；检查调用确定性结构检查，查看读取实际导出的 PNG。图片通过生图连接获取；视觉、叙事与关系由模型结合真实页图判断。工具收据记录精确输入、输出与产物，不把父步骤输入冒充子步骤。

### 内部工具及同任务闭环

以下能力通过冻结方法授权和路线约束派发；公开入口仍仅为 `ppt_context` 与 `ppt_invoke_skill`。

| 内部工具 | 用途 |
| --- | --- |
| `ppt_context` | 按来源、页面和方法读取冻结上下文 |
| `ppt_map_data` | 绑定并读取真实来源数据 |
| `ppt_save_design` | 保存整稿设计与逐页蓝图 |
| `ppt_write_page` | 写入可编辑原生页面对象 |
| `ppt_template_view` | 查看已导出的模板页图 |
| `ppt_fill_template_page` | 填充原生文字、已声明图片槽或内容区 |
| `ppt_generate_image` | 调用工作台生图连接 |
| `ppt_patch` | 按目标范围修改现有对象 |
| `ppt_publish` | 导出、编译并生成实际页图 |
| `ppt_check` | 运行确定性检查 |
| `ppt_view` | 查看对应构建的实际页图 |
| `ppt_record_review` | 保存制作智能体的阶段自查 |

首稿模式 `firstDraftOnly` 在首次发布后停止自动修改，保留首稿与已知问题。用户授权精修后，针对实际问题和指定对象修改，复验受影响的页面。仍有阻塞问题时记录原因。

## 状态、证据与恢复

项目 `project.json` 保存当前对象，版本与编辑历史保存在项目目录；大纲版本、模型运行文件及产物分别持久化。任务数据库保存任务、事件、步骤和收据，模型请求/响应及工具输入输出保存在任务目录。实际路径由任务记录和项目决定；凭据不属于这些产物。运行控制中心按收据、父子步骤、产物和显式 Skill 事件构建执行画布；缺少的关系保持未知，不从相邻步骤推测。实际 Office 页图、结构检查、模型自查和人工验收分别是不同证据。

任务可取消；已完成的有效步骤和响应可复用。真实错误或未知结果保留其状态，不自动重试或续跑；同一任务内针对已知检查问题的正常修复和复验属于允许的工作流。当前项目修改后需以最新版本和范围为准，不能把旧设计源覆盖到用户新修改的对象。历史任务保留冻结方法和原有结果，不因源码更新而改写。[恢复说明](app/docs/generation-recovery.md)与[执行记录](app/docs/generation-records.md)列出具体边界。

## 接口与维护

| 接口或目录 | 作用 |
| --- | --- |
| `/api/state`、`/api/runtime` | 项目状态与只读运行身份、源码指纹 |
| `/api/upload`、`/api/outline`、`/api/outline-create`、`/api/outline-chat`、`/api/outline-save` | 资料接入及版本化大纲 |
| `GET /api/quark-gallery/overview/<sha256>.jpg` | 按当前快照校验重导总览，页码裁切复用同一张图 |
| `GET /api/quark-gallery`、`GET /api/quark-gallery/native/<sha256>.png` | 读取图库与已登记原生预览 |
| `POST /api/quark-gallery/material`、`POST /api/quark-gallery/review` | [配图复核](app/src/pptflow/template_review.py)分开存储本机对照图和可撤销的结论，不改写网盘 |
| `POST /api/quark-gallery/preview` | 获取所选文稿的唯一配图并缓存，首次读取会访问夸克 |
| `GET /api/resource-library`、`/info`、`/detail`、`/duplicates.csv` | 三库检索、统计、原页及对象证据、全目录去重清单。子路径均相对于 `/api/resource-library` |
| `POST /api/resource-library/sync` | 从已封存记录增量更新本地检索字段，不修改标注或模型连接 |
| `POST /api/resource-library/inspect` | 按保留编号、页号和原件 SHA-256 读取所选夸克文件，登记本页对象。编辑范围由同源适配声明决定 |
| `GET /api/template-index`、`POST /api/template-analyze` | 检索外部预览与提交视觉标注。后者需要工作台模型连接，会产生模型用量 |
| `POST /api/template-match` | 根据大纲与模板偏好，在本地计算同套推荐与逐页候选 |
| `/api/agent`、`/api/agent/workflows`、`/api/agent/skills/<ref>` | 启动任务、查询注册方法和正文 |
| `/api/agent/runs/<id>/{events,trace,graph,summary,deliverables}`、`/step?id=<stepId>` | 只读任务证据与步骤输入输出 |
| `/api/patch`、`/api/ai-revise`、`/api/editor-undo`、`/api/editor-redo` | 范围修改及项目历史 |
| `/api/build`、`/api/render`、`/api/office-open`、`/api/office-sync`、`/api/office-import` | 构建、导图及桌面往返 |
| `/api/model`、`/api/image-model` | 工作台内存连接设置 |
| `app/agent-skills`、`app/vendor` | 项目方法注册与锁定上游，修订来源各自独立 |
| `.aippt`、`aippt-projects`、`materials` | 本机私有设置/模板、用户项目和原始资料；不纳入源码发行 |
| `workflow`、`experiments` | 维护脚本、合成输入和必要的单页证据 |

项目接口可带 `/p/<id>` 前缀，变更受项目令牌、修订与任务范围约束，完整契约见 `app/schemas` 和源码。[工作流入口](workflow/README.md)提供目录一致性和 8080 只读检查；单页真实模型验证默认仅预览，须当前任务授权后执行，不能用本地夹具或历史结果冒充。产品版本来源、启动路径和发行说明以 [交付说明](交付说明.md) 为准；当前候选没有宣称全新 Windows、WPS 本体、所有模板或整稿业务通过。

## 历史验证记录

[1.19 单页制作](workflow/evidence/current/README.md#119-真实单页任务摘要)使用已保存大纲。[1.20.2 单页定向精修](workflow/evidence/current/README.md)只覆盖既有页面。[清理验收](workflow/evidence/current/cleanup-acceptance-20261204/README.md)只读核对当时的数据。各版本模型调用、Office 检查和主入口验收范围见原收据。

[1.21.2 实测](workflow/audit-resolution-1.21.md#business-run-1-21-2) · [1.21.3 记录](workflow/audit-resolution-1.21.md#follow-up-1-21-3) · [1.21.4 记录](workflow/audit-resolution-1.21.md#follow-up-1-21-4) · [1.21.5 记录](workflow/audit-resolution-1.21.md#follow-up-1-21-5) · [1.21.5 实测](workflow/audit-resolution-1.21.md#business-run-1-21-5) · [1.21.6 记录](workflow/audit-resolution-1.21.md#follow-up-1-21-6) · [1.21.8 验收](workflow/audit-resolution-1.21.md#acceptance-1-21-8) · [1.21.10 验收](workflow/audit-resolution-1.21.md#acceptance-1-21-10)
