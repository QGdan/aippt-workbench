# 工作流、维护工具与当前证据

产品版本统一读取 `app/pyproject.toml`；默认工作流 `presentation@14`，Skill 修订独立。根目录 `AGENTS.md` 规定每次修改后核对版本与路径。开发由 gpt-6.1-sol 审核优化，gpt-6.1-terra 执行，由宿主实际选模。

## 维护入口

```powershell
python -B -X utf8 workflow/check-project-consistency.py --sync-readmes
python -B -X utf8 workflow/check-project-consistency.py
python -B -X utf8 workflow/package-aippt.py
python -B -X utf8 workflow/check-release-package.py
```

目录索引脚本只更新 README 中的标记区，保留手写说明。覆盖 app/workflow 自维护目录；第三方锁定源码和依赖不改写，运行目录由入口说明。打包自动读取产品版本，不包含用户内容。

## PPT 验证与工具复用

八页合成输入与固定大纲在 [fixtures](fixtures/README.md)，不再依赖已删除的历史项目。

```powershell
python -B -X utf8 workflow/check-codex-ppt-live.py --directory experiments/new-case --template editorial-story --phase create
python -B -X utf8 workflow/check-codex-ppt-live.py --directory experiments/new-case --phase refine --goal-file path/to/change.txt --review-slides P03
```

真实制作需要运行中工作台已配置的主模型与生图连接；脚本只调用 API，不读取凭据。可用 `--goal-file` 提供具体制作目标。调用会产生真实模型用量，按任务需要运行；本轮清理没有重复跑业务模型。

`collect-business-demo.py` 收集页图和数据证据，`check-business-editability.py` 在隔离副本实际编辑，`check-native-template-fidelity.py` 检查原版保持；传入新案例目录使用。`check-execution-records-browser.cjs` 读取新案例 journal，通过 `PPTFLOW_CASE_DIR` 指定，历史任务已清理，不能再作为默认基线。结构检查优先使用产品内 `ppt_check` / CLI `check`，不每轮重写脚本。

模板构建/发布脚本复用已有实现；夸克工具调用独立安装的官方 Skill CLI，账号配置由官方工具管理。全库标注仍暂停，维护脚本的存在不代表授权继续处理全库。

## 当前结论与下一步

[案例摘要](template-adaptation-report.md) · [真实问题及修复计划](first-draft-quality-plan.md) · [当前证据](evidence/current/README.md)

先改善设计与制作的首稿质量，再缩短对象查询和批量改稿。当前测试未证明整体提效。旧阶段报告、研究和一次性测试脚本已移除；需要追溯时查 Git 历史，不恢复成第二套操作流程。

<!-- directory-inventory -->

## 目录、版本与调用

可复用维护脚本、业务样例和当前问题台账。真实模型验证通过运行中工作台 API 调用内存连接。

产品版本统一读取 [pyproject.toml](../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [evidence/](evidence/README.md) | 子目录职责、文件与调用说明见入口。 |
| [fixtures/](fixtures/README.md) | 子目录职责、文件与调用说明见入口。 |
| [template-profiles/](template-profiles/README.md) | 子目录职责、文件与调用说明见入口。 |
| [build-design-library.py](build-design-library.py) | Publish honest previews from the same editable recipes used by production. |
| [build-template-library.py](build-template-library.py) | Export official template workspaces and make overviews from actual Office pages. |
| [build-template-packs.py](build-template-packs.py) | Build project-owned template workspaces and publish their actual PowerPoint previews. |
| [check-business-editability.py](check-business-editability.py) | Edit the actual deck in an isolated PowerPoint copy, save/reopen, verify charts and objects. |
| [check-codex-ppt-live.py](check-codex-ppt-live.py) | Reuse the eight-page case; actual Codex calls go through workbench memory connections. |
| [check-desktop-save.ps1](check-desktop-save.ps1) | PowerShell 启动或系统集成脚本。 |
| [check-execution-records-browser.cjs](check-execution-records-browser.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [check-native-template-fidelity.py](check-native-template-fidelity.py) | Prove actual generated PPTX retained original design parts, independently of model opinions. |
| [check-project-consistency.py](check-project-consistency.py) | Check product versions and owned-directory guides; refresh inventories with --sync-readmes. |
| [check-release-package.py](check-release-package.py) | Extract the source release and check startup and compilation with installed dependencies. |
| [check-svg-marker-normalization.cjs](check-svg-marker-normalization.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [check-template-index-browser.cjs](check-template-index-browser.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [check-template-library-browser.cjs](check-template-library-browser.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [cleanup-summary.json](cleanup-summary.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [collect-business-demo.py](collect-business-demo.py) | Collect actual Office pages and inspect editable evidence; never call a model. |
| [development-workflow.json](development-workflow.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [first-draft-quality-plan.md](first-draft-quality-plan.md) | 首稿质量优先：真实问题反馈与定向修复计划 |
| [inventory-quark-templates.py](inventory-quark-templates.py) | Resume a read-only directory inventory using the separately installed official CLI. |
| [package-aippt.py](package-aippt.py) | Package the local source release without user projects, credentials or installed dependencies. |
| [prepare-template-index.py](prepare-template-index.py) | Prepare a streaming template/preview manifest on a workstation or cloud processing node. |
| [process-template-index.py](process-template-index.py) | Import a streamed manifest or label pending previews through the workbench's configured model. |
| [publish-original-template.py](publish-original-template.py) | Publish an already rendered private original PPTX, without rebuilding its design. |
| [quark-client.py](quark-client.py) | Run the separately installed official CLI; never read its account/token configuration. |
| [sync-quark-previews.py](sync-quark-previews.py) | Retrieve a bounded batch of paired preview images through the official CLI. |
| [template-adaptation-report.md](template-adaptation-report.md) | 原版模板适配与设计约束审核 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
