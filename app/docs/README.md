# 现行功能指南

当前版本与方法见[根说明](../../README.md)。使用指南覆盖现行功能；退役 SVG 资源与样本脚本见[归档入口](../../archive/README.md)，不作为当前维护命令，也不由正文索引工具递归改写。

常用入口为[工作台操作](workbench.md)、[图库和外部索引](external-template-index.md)、[制作包能力](template-packs.md)、[原版适配](original-template-adaptation.md)与[任务记录](generation-records.md)。当前范围见[1.22 验收](../../workflow/audit-resolution-1.22.md)，历史结论保留原版本。

<!-- directory-inventory -->

## 目录、版本与调用

现行功能、API、驱动、配色与交付边界说明；历史成果保持原版本，退役 SVG 归档内部正文另行维护。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [agent-execution.md](agent-execution.md) | 智能体目标执行与持久化 AG01–AG05c、AG03d |
| [agent-images.md](agent-images.md) | 独立生图模型与单页插图 AG05a |
| [agent-office.md](agent-office.md) | Agent 按需导出 PDF 与 Office 检查 AG04b |
| [agent-quality.md](agent-quality.md) | 可选结构检查与局部修复 AG04a |
| [codex-driver.md](codex-driver.md) | Codex驱动与PPT MCP |
| [conversation-history.md](conversation-history.md) | 连续修改的历史预览与按轮找回 AG03d |
| [external-template-index.md](external-template-index.md) | 外部模板预览索引 |
| [generation-records.md](generation-records.md) | 运行控制中心与执行追踪 |
| [generation-recovery.md](generation-recovery.md) | 模型生成与断点恢复 |
| [ingest.md](ingest.md) | 真实材料接入（WF08） |
| [lightweight-skills.md](lightweight-skills.md) | 阶段方法与执行引擎 |
| [model-pipeline.md](model-pipeline.md) | 模型接口与可恢复任务执行 |
| [original-template-adaptation.md](original-template-adaptation.md) | 单套原版模板内容适配 |
| [planning.md](planning.md) | 证据台账、逐页大纲与素材任务 |
| [pptx-import.md](pptx-import.md) | SVG 页内模块导入（WF06） |
| [presentation-checks.md](presentation-checks.md) | PPT检查工具 |
| [presentation-color-guidance.md](presentation-color-guidance.md) | 演示文稿配色：来源与首稿决策 |
| [provider-integration.md](provider-integration.md) | 当前模型接入与官方文档核对 |
| [revision.md](revision.md) | 页级与对象级修订 |
| [scene-routing.md](scene-routing.md) | 场景与素材路线：WF13实测结论 |
| [skill-driven-agent.md](skill-driven-agent.md) | Skill驱动接口 |
| [studio-context.md](studio-context.md) | 结构化设计与原文回查 |
| [svg-support.md](svg-support.md) | SVG 适配器 0.1.0 支持范围 |
| [task-controls.md](task-controls.md) | 任务暂停、继续与取消 AG03b / AG03f |
| [task-dialog.md](task-dialog.md) | 原任务补充信息与续接 AG03a |
| [task-followups.md](task-followups.md) | 完成后的关联修改轮次 AG03c |
| [template-packs.md](template-packs.md) | 模板资源、自由构图与原版适配 |
| [themes-and-preview.md](themes-and-preview.md) | 科研主题、角色模板与离线预览 |
| [workbench.md](workbench.md) | 工作台操作 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
