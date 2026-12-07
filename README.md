# AIPPT 智能体工作台

当前版本：1.21.8（补丁开发候选，未打包） · 默认工作流 `presentation@23`。

1.21.8 为未打包的宿主路径兼容补丁，默认 `presentation@23`（设计 `ppt-art-director@10`、制作 `ppt-upstream-author@10`）。四套退役 SVG 模板与已发布资产采用 `archive/retired-svg-templates/` 镜像归档；旧任务 URL 维持，宿主从归档读取历史已发布资产。新任务继续按配色规则自由构图，夸克原版保持可选。本版正式 8080 六项 GET 及 48 个旧资源 HTTP 哈希比对通过；116 个原始文件移动时已校验哈希，随后仅维护 README 与历史脚本定位。1.21.8 正式 Edge 浏览器核对通过，真实模型无新增；1.21.7 已验证成果及更早历史保持原版本归属。

本机网页沟通资料与大纲、制作可编辑 PPT、查看实际 PowerPoint 页图并定向改稿；支持桌面编辑后导入。新任务默认使用本地 Codex 驱动；原生 Agent 驱动已[冻结](frozen/native-agent-1.16.0/README.md)。主模型、生图模型由工作台设置提供。

```powershell
.\setup-aippt.ps1  # 首次安装
.\start-aippt.ps1
```

打开 [工作台](http://127.0.0.1:8080/)。需要 Python 3.12+、Node、PowerShell 7、Edge、中文字体；实际页图/PDF 需要 PowerPoint。密钥仅存服务内存，重启后在设置恢复连接。

| 入口 | 内容 |
| --- | --- |
| [app](app/README.md) | 产品源码、运行配置、模板与功能说明 |
| [workflow](workflow/README.md) | 维护工具、可复用业务输入、当前问题台账与后续计划 |
| [技术交接](技术交接报告.md) | 当前状态、运行资料与已知边界 |
| [技术实现](AIPPT智能体技术实现文档.md) | 调度流程、API、数据与工具关系 |
| [审计输入（历史）](AIPPT后续技术实施与验收指南.md) | 1.19.1 时的审计建议，字段不代表当前 API；现行实现以技术实现文档为准 |
| [执行画布与证据链](app/docs/generation-records.md#执行链与证据边界) | 输入到交付的连接、可证明关系及尚未实现范围 |
| [候选与验收状态](workflow/development-workflow.json) | 1.21.8 / presentation@23 正式 8080 六项 GET、48 个资源比对及 Edge 浏览器通过；[完整验收](workflow/audit-resolution-1.21.md#acceptance-1-21-8) |
| [配色来源与首稿决策](app/docs/presentation-color-guidance.md) | 设计来源、色彩角色与实际页面应用 |
| [路线一：原生模板填充](路线一_原生模板填充技术实现文档.md) | 内容绑定、原版保持、原生对象与定向改稿的拟实施方案 |
| [路线二：整页图像与可编辑化](路线二_整页图像生成与可编辑化技术实现文档.md) | 整页生图、图片稿、Codia 转换及编辑性核对的拟实施方案 |
| [交付说明](交付说明.md) | 启动、发行包与验收范围 |
| [AGENTS](AGENTS.md) | 开发分工、目录维护与版本一致性要求 |
| [archive](archive/README.md) | 退役 SVG 资源镜像、历史发行及 Git 恢复入口；不参与现行正文索引维护 |
| [dist](dist/README.md) | 当前源码发行说明；当前版本未打包 |

本机 `.aippt/` 保存私有模板、索引和设置；`aippt-projects/` 保存用户项目；`experiments/` 保留必要的单页验证与复现证据；`examples/` 是默认启动文稿；`materials/` 是清理时保全的原始上传资料。各入口有说明，不提交用户内容或凭据。现行 `app/`、`workflow/` 目录由 README 说明职责与版本；`archive/` 保留历史入口，不递归生成或更新正文索引。

八页压测与继续修稿已取消并清理；保留16项真实问题、合成输入和两套私有模板。研发验证不自动调用模型或重试；不再预设请求数、轮数或累计时间额度。当前默认按配色规则自由 SVG 构图，夸克原版可选并按适配声明使用；完整模板引擎仍有待办，生图及图像转换路线暂缓。两条路线文档保留方案与未验证边界。范围与历史问题见 [路线计划](workflow/first-draft-quality-plan.md)。

2026-12-04完成路线预处理、Skill职责与模板规则来源统一；单页原生换字、设计保持及Office编辑保存已本地核对，该次模板本地核对模型调用为零；另有已保存的 1.19 真实单页任务，见 [单页记录](workflow/evidence/current/README.md#119-真实单页任务摘要)。运行控制中心保留分层界面，配色统一跟随外观设置；直接显示执行画布、工具流水、Skill冻结/备载/请求/加载/调用证据、服务与问题检查器。输入输出按精确操作读取，缺失字段不补造，审核发现可定位轮次与收据。详见[历史本地摘要](workflow/evidence/current/native-template-preflight-20261204/README.md)；完整模板引擎仍有待办，图像转换路线暂缓。

1.20.2 / `presentation@20` 增加已保存设计的按需回读、带来源的素材查看和继承稿预检复用；导入 PowerPoint 时保留原部件映射，防止单页或非连续页改动未写回。新行为以本地测试与实际工作台任务证据分别记录，逐页可按内容自由选择或更换模板、调整对象及自绘，不规定模板与 SVG 页的比例；历史任务继续使用原冻结方法。

交付验收统一使用 **http://127.0.0.1:8080/**。`python -B -X utf8 workflow/check-main-workbench.py`只读核对当前运行身份、启动源码、路线、Skill、模板和历史记录；8081等临时预览不算主工作台已交付，规则见[AGENTS.md](AGENTS.md)。

开发审核与优化由 gpt-6.1-sol 负责，gpt-6.1-terra（推理强度高） 执行；由宿主实际选模，与工作台 PPT 模型设置独立。每次修改后运行 `python -B -X utf8 workflow/check-project-consistency.py`，新增/移动文件时加 `--sync-readmes`。

[私有源码仓库](https://github.com/QGdan/aippt-workbench)；历史研究和旧源码按 Git 提交查询，不以旧报告作为当前状态。
