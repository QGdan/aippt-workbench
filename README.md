# AIPPT 智能体工作台

当前版本：1.14.1 · 默认工作流 `presentation@14`。

本机网页沟通资料与大纲、制作可编辑 PPT、查看实际 PowerPoint 页图并定向改稿；支持桌面编辑后导入。Codex 驱动与原有驱动共用 PPT 工具内核，主模型、生图模型由工作台设置提供。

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
| [交付说明](交付说明.md) | 启动、发行包与验收范围 |
| [AGENTS](AGENTS.md) | 开发分工、目录维护与版本一致性要求 |
| [archive](archive/README.md) | Git 历史恢复入口，无重复旧发行包 |
| [dist](dist/README.md) | 当前源码发行包生成说明 |

本机 `.aippt/` 保存私有模板、索引和设置；`aippt-projects/` 保存用户项目；`experiments/` 仅保留最新案例交付；`examples/` 是默认启动文稿；`materials/` 是清理时保全的原始上传资料。各入口有说明，不提交用户内容或凭据。

本轮清理旧研究、历史测试项目、重复发行和请求日志；保留最新八页交付、16项真实问题、可复用输入和两套私有原版模板。首稿曾有4/8页需返工，未证明整体提效。后续按 [首稿质量计划](workflow/first-draft-quality-plan.md) 优化首次生成，缓存、自研 Agent 与全库标注继续暂缓。

开发审核与优化由 gpt-6.1-sol 负责，gpt-6.1-terra 执行；由宿主实际选模，与工作台 PPT 模型设置独立。每次修改后运行 `python -B -X utf8 workflow/check-project-consistency.py`，新增/移动文件时加 `--sync-readmes`。

[私有源码仓库](https://github.com/QGdan/aippt-workbench)；历史研究和旧源码按 Git 提交查询，不以旧报告作为当前状态。
