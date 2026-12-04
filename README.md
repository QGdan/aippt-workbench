# AIPPT 智能体工作台

当前版本：1.21.0（开发候选） · 默认工作流 `presentation@21`。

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
| [1.21 审计修复状态](workflow/audit-resolution-1.21.md) | 逐项实现、验证与未覆盖范围 |
| [路线一：原生模板填充](路线一_原生模板填充技术实现文档.md) | 内容绑定、原版保持、原生对象与定向改稿的拟实施方案 |
| [路线二：整页图像与可编辑化](路线二_整页图像生成与可编辑化技术实现文档.md) | 整页生图、图片稿、Codia 转换及编辑性核对的拟实施方案 |
| [交付说明](交付说明.md) | 启动、发行包与验收范围 |
| [AGENTS](AGENTS.md) | 开发分工、目录维护与版本一致性要求 |
| [archive](archive/README.md) | Git 历史恢复入口，无重复旧发行包 |
| [dist](dist/README.md) | 当前源码发行包生成说明 |

本机 `.aippt/` 保存私有模板、索引和设置；`aippt-projects/` 保存用户项目；`experiments/` 保留必要的单页验证与复现证据；`examples/` 是默认启动文稿；`materials/` 是清理时保全的原始上传资料。各入口有说明，不提交用户内容或凭据。每个文件夹下面都有readme.md文件帮助快速了解当前文件夹及相关文件版本，请修改后完善readme.md文档，有助于项目版本一致性。

八页压测与继续修稿已取消并清理；保留16项真实问题、合成输入和两套私有模板。研发验证不自动调用模型或重试；不再预设请求数、轮数或累计时间额度。两条路线已形成独立技术方案，尚未完成接入与业务验证；建议模板填充作为稳定交付主线，整页图像作为视觉探索路线。范围与历史问题见 [路线计划](workflow/first-draft-quality-plan.md)。

2026-12-04完成路线预处理、Skill职责与模板规则来源统一；单页原生换字、设计保持及Office编辑保存已本地核对，该次模板本地核对模型调用为零；另有已保存的 1.19 真实单页任务，见 [单页记录](workflow/evidence/current/README.md#119-真实单页任务摘要)。运行控制中心保留分层界面，配色统一跟随外观设置；直接显示执行画布、工具流水、Skill冻结/备载/请求/加载/调用证据、服务与问题检查器。输入输出按精确操作读取，缺失字段不补造，审核发现可定位轮次与收据。详见[本轮摘要](workflow/evidence/current/native-template-preflight-20261204/README.md)；完整模板引擎及图像转换能力仍待推进。

1.20.2 / `presentation@20` 增加已保存设计的按需回读、带来源的素材查看和继承稿预检复用；导入 PowerPoint 时保留原部件映射，防止单页或非连续页改动未写回。新行为以本地测试与实际工作台任务证据分别记录，逐页可按内容自由选择或更换模板、调整对象及自绘，不规定模板与 SVG 页的比例；历史任务继续使用原冻结方法。

交付验收统一使用 **http://127.0.0.1:8080/**。`python -B -X utf8 workflow/check-main-workbench.py`只读核对当前运行身份、启动源码、路线、Skill、模板和历史记录；8081等临时预览不算主工作台已交付，规则见[AGENTS.md](AGENTS.md)。

开发审核与优化由 gpt-6.1-sol 负责，gpt-6.1-terra（推理强度高） 执行；由宿主实际选模，与工作台 PPT 模型设置独立。每次修改后运行 `python -B -X utf8 workflow/check-project-consistency.py`，新增/移动文件时加 `--sync-readmes`。

[私有源码仓库](https://github.com/QGdan/aippt-workbench)；历史研究和旧源码按 Git 提交查询，不以旧报告作为当前状态。
