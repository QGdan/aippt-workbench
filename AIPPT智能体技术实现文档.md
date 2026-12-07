# AIPPT 工作台技术流程与运行边界

当前版本：1.21.8（补丁开发候选，未打包）。产品版本以 [app/pyproject.toml](app/pyproject.toml) 为准；默认工作流 `presentation@23`。

1.21.8 为未打包的宿主路径兼容补丁，默认 `presentation@23`（设计 `ppt-art-director@10`、制作 `ppt-upstream-author@10`）。四套退役 SVG 模板与已发布资产采用 `archive/retired-svg-templates/` 镜像归档；旧任务 URL 维持，宿主从归档读取历史已发布资产。新任务继续按配色规则自由构图，夸克原版保持可选。本版正式 8080 六项 GET 及 48 个旧资源 HTTP 哈希比对通过；116 个原始文件移动时已校验哈希，随后仅维护 README 与历史脚本定位。1.21.8 正式 Edge 浏览器核对通过，真实模型无新增；1.21.7 已验证成果及更早历史保持原版本归属。

历史结果：1.21.3 的 8080 源码/注册核对与离线测试（65 通过、7 冻结跳过）见[历史审计](workflow/audit-resolution-1.21.md#follow-up-1-21-3)；1.21.2 的主入口与候选补导出见[实测归档](workflow/audit-resolution-1.21.md#business-run-1-21-2)。各自保留原边界，不作为 1.21.8 验收。

## 运行与数据流

从根目录运行 `setup-aippt.ps1`（首次）及 `start-aippt.ps1`，打开 `http://127.0.0.1:8080/`。启动脚本经 `app/pptflow.ps1` 启动 Python 工作台，默认示例项目为 `examples/workbench`，其他项目通过 `/p/<id>/` 隔离。Python 提供 HTTP、任务、持久化和工具；浏览器由 `app/web` 提供；Node 编译原生对象；PowerPoint 负责实际导图与 PDF。需要 Python、Node、PowerShell、中文字体及相应 Office 环境。设置的主模型和生图连接保存在服务内存，重启后需要恢复，勿将密钥写入项目或测试脚本。

```mermaid
flowchart LR
 U[网页上传资料与大纲] --> A[冻结项目、大纲、路线和方法]
 A --> C[本机 Codex CLI]
 C --> B[本机 Broker 模型转发]
 C --> M[MCP: context / invoke_skill]
 M --> S[冻结 Skill 与路线权限校验]
 S --> T[内部工具: 设计、制作、检查、改稿]
 T --> O[原生导出、编译、Office 页图]
 O --> R[实际问题修复和复验]
 R --> D[PPTX / PDF / 桌面往返]
 A -.收据.-> E[任务数据库与运行文件]
 T -.输入输出.-> E
 O -.产物和哈希.-> E
 E --> G[执行画布、工具流水与问题检查器]
```

资料接收支持常见文档、表格和图片；原文件、来源及解析限制留存，资料文本不作为执行指令。扫描件无可读文字时不虚构识别。大纲包含逐页目标、要点、来源和备注；保存为项目内版本，生成请求冻结所选版本。整稿设计、逐页制作及局部改稿按照项目、目标页和路线约束执行，桌面副本编辑后可导入或同步。原生模板和图像路线能力以实际工具与[路线计划](workflow/first-draft-quality-plan.md)为准，不能将方案当作已实现。

## 驱动、Skill 与工具权限

新任务由 `agent/workbench.py` 冻结任务上下文，`agent/codex_driver.py` 启动本机 Codex CLI；隔离 `CODEX_HOME`，使用只读沙箱及不交互审批参数。临时本机 Broker 转发工作台内存模型连接并记录供应商请求、响应和用量；MCP 通过 `python -m pptflow mcp` 的 stdio 会话连接 Broker，绑定任务和项目。公开 MCP 工具仅有 `ppt_context`、`ppt_invoke_skill`；后者校验冻结 Skill、模式、路线及工具授权，再派发内部工具。内部工具不等于公开 MCP 目录。旧原生驱动已冻结在 [frozen/native-agent-1.16.0](frozen/native-agent-1.16.0/README.md)，历史记录可读取，不作为当前在线驱动。

| 阶段 | 注册方法 | 主要内部权限或作用 |
| --- | --- | --- |
| planning | `ppt-content-plan@1` | 资料与大纲规划；注册存在不证明本次实际调用 |
| design | `ppt-art-director@10` | `ppt_context`、`ppt_template_view`、`ppt_save_design` |
| production | `ppt-upstream-author@10` | `ppt_map_data`、`ppt_write_page`、`ppt_fill_template_page`、`ppt_generate_image`，有限新增只读 `ppt_context` |
| refinement | `ppt-deck-editor@6` | 上下文、补丁、逐页制作、模板填充、查看和检查 |
| delivery | `ppt-deliver@6` | 发布、查看、检查、记录审核 |

上表按默认 `presentation@23` 工作流注册表同步设计/制作 @10；现行指南为按配色规则自由构图与可选夸克原版适配。1.21.7 的正式 GET、浏览器与离线验证保持历史归属；1.21.8 仅调整宿主路径兼容，正式 8080 六项 GET 与 48 个旧资源比对通过，见[本版验收](workflow/audit-resolution-1.21.md#acceptance-1-21-8)；正式 Edge 浏览器核对通过，真实模型无新增。历史 `presentation@22` 及旧冻结方法保留；注册引用不证明本轮实际调用。`ppt-content-plan@1` 的注册没有 `mcpTools` 字段；历史 1.19 真实单页任务使用已保存大纲，并未验证从零生成大纲。

实际可用集合会按模式和路线收缩，以冻结注册表与运行时校验为准。Skill 冻结、备载、请求、加载、显式调用是不同证据；只有相应成功调用事件才能证明调用，不得由注册或加载推断。详见 [Codex 驱动](app/docs/codex-driver.md)及[执行记录](app/docs/generation-records.md)。旧修订仍有历史和测试引用，保留以兼容冻结方法。

内部工具沿用既有制作服务：数据映射读取真实来源；原生页面或模板填充输出编辑对象；发布按路线导出和导入 PPTX，编译并预览，实际导图依赖 Office；检查调用确定性结构检查，查看读取实际导出的 PNG。图片通过生图连接获取；视觉、叙事与关系由模型结合真实页图判断。工具收据记录精确输入、输出与产物，不把父步骤输入冒充子步骤。历史 `presentation@17` 指导针对真实检查错误在同一任务修复和复验；未知结果的付费请求不自动重发。


### 内部工具及同任务闭环

以下能力通过冻结方法授权和路线约束派发；公开入口仍仅为 `ppt_context` 与 `ppt_invoke_skill`。

| 内部工具 | 用途 |
| --- | --- |
| `ppt_context` | 按来源、页面和方法读取冻结上下文 |
| `ppt_map_data` | 绑定并读取真实来源数据 |
| `ppt_save_design` | 保存整稿设计与逐页蓝图 |
| `ppt_write_page` | 写入可编辑原生页面对象 |
| `ppt_template_view` | 查看已导出的模板页图 |
| `ppt_fill_template_page` | 按声明内容区填充原生模板 |
| `ppt_generate_image` | 调用工作台生图连接 |
| `ppt_patch` | 按目标范围修改现有对象 |
| `ppt_publish` | 导出、编译并生成实际页图 |
| `ppt_check` | 运行确定性检查 |
| `ppt_view` | 查看对应构建的实际页图 |
| `ppt_record_review` | 保存制作智能体的阶段自查 |

历史 `presentation@17` 允许同一会话根据已知问题续修：页已保存但未发布时继续发布；原生补丁未发布时重新发布并检查；文字越界等真实问题应修复并复验。当前仍有阻塞问题时不得报告完成；修复无变化时停止并保留原因。供应商结果未知时不自动重发。具体工具返回和可修复范围仍以本次收据为准。

## 状态、证据与恢复

项目 `project.json` 保存当前对象，版本与编辑历史保存在项目目录；大纲版本、模型运行文件及产物分别持久化。任务数据库保存任务、事件、步骤和收据，模型请求/响应及工具输入输出保存在任务目录。实际路径由任务记录和项目决定；凭据不属于这些产物。运行控制中心按收据、父子步骤、产物和显式 Skill 事件构建执行画布；缺少的关系保持未知，不从相邻步骤推测。实际 Office 页图、结构检查、模型自查和人工验收分别是不同证据。

任务可取消；已完成的有效步骤和响应可复用。真实错误或未知结果保留其状态，不自动重试或续跑；同一任务内针对已知检查问题的正常修复和复验属于允许的工作流。当前项目修改后需以最新版本和范围为准，不能把旧设计源覆盖到用户新修改的对象。历史任务保留冻结方法和原有结果，不因源码更新而改写。[恢复说明](app/docs/generation-recovery.md)与[执行记录](app/docs/generation-records.md)列出具体边界。

## 接口与维护

| 接口或目录 | 作用 |
| --- | --- |
| `/api/state`、`/api/runtime` | 项目状态与只读运行身份、源码指纹 |
| `/api/upload`、`/api/outline`、`/api/outline-create`、`/api/outline-chat`、`/api/outline-save` | 资料接入及版本化大纲 |
| `/api/agent`、`/api/agent/workflows`、`/api/agent/skills/<ref>` | 启动任务、查询注册方法和正文 |
| `/api/agent/runs/<id>/{events,trace,graph,summary,deliverables}`、`/step?id=<stepId>` | 只读任务证据与步骤输入输出 |
| `/api/patch`、`/api/ai-revise`、`/api/editor-undo`、`/api/editor-redo` | 范围修改及项目历史 |
| `/api/build`、`/api/render`、`/api/office-open`、`/api/office-sync`、`/api/office-import` | 构建、导图及桌面往返 |
| `/api/model`、`/api/image-model` | 工作台内存连接设置 |
| `app/agent-skills`、`app/vendor` | 项目方法注册与锁定上游，修订来源各自独立 |
| `.aippt`、`aippt-projects`、`materials` | 本机私有设置/模板、用户项目和原始资料；不纳入源码发行 |
| `workflow`、`experiments` | 维护脚本、合成输入和必要的单页证据 |

项目接口可带 `/p/<id>` 前缀，变更受项目令牌、修订与任务范围约束，完整契约见 `app/schemas` 和源码。[工作流入口](workflow/README.md)提供目录一致性和 8080 只读检查；单页真实模型验证默认仅预览，须当前任务授权后执行，不能用本地夹具或历史结果冒充。产品版本来源、启动路径和发行说明以 [交付说明](交付说明.md) 为准；当前候选没有宣称全新 Windows、WPS 本体、所有模板或整稿业务通过。

## 当前真实验证边界

[1.19 单页记录](workflow/evidence/current/README.md#119-真实单页任务摘要)是此前授权下使用 `presentation@17` 的真实模型任务：使用已保存的大纲，产出单页 PPTX、PDF 和实际页图；结构及 Office 检查与模型自查分别记录。尚未完成从零大纲生成、独立视觉/事实审查及编辑—保存—重开验证，不代表整稿业务通过。[历史单页记录入口](workflow/evidence/current/README.md)另保留 1.20.2 既有单页定向精修的模型与 Office 证据，范围不扩展到整稿精修；普通 improve 的发布当前性只读接口仍标未验证。[2026-12-04 清理验收](workflow/evidence/current/cleanup-acceptance-20261204/README.md)只读检查当时的现有数据，未新建模型任务或运行 Office。上述历史证据均不作为当前 1.21.8 的运行或真实业务验收。

1.21.1 实测失败与 1.21.2 的主入口验收、离线回放及真实单页候选补导出均按历史分开保存。1.21.3 历史源码/注册验收见[审计记录](workflow/audit-resolution-1.21.md#follow-up-1-21-3)。

历史 1.21.4 的已适配原版展示选择、冻结模板颜色/字体角色与风格建议按[历史审计](workflow/audit-resolution-1.21.md#follow-up-1-21-4)记录；主入口与绿金本地单页已核对，真实模型执行及风格建议效果待验。

历史 1.21.5 的编辑叙事 @2 第 9 页图文版式及新任务风格面板见[历史审计](workflow/audit-resolution-1.21.md#follow-up-1-21-5)，该次记录限正式主入口、第 9 页发布与实际 Office 输出；后续[真实模型单页](workflow/audit-resolution-1.21.md#business-run-1-21-5)为单个任务 38 次请求、completed，自动修补标题后第二次发布；首稿停止边界失败，不与第 9 页零模型样张混用。

历史 1.21.6 的启动默认/驱动统一与首稿构图总控台信息按[历史审计](workflow/audit-resolution-1.21.md#follow-up-1-21-6)记录，正式 8080 最终 6 组与证据卡实看已通过；新任务首稿风格合同 revision=3，页上保留必要限定，其余进讲稿。首次发布后停止自动修补的逻辑已实现，22 项定向零模型用例通过；该结论限实现与本地测试，真实模型停止行为尚未新增实测。
