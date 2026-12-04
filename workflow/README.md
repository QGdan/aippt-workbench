# 工作流、维护工具与当前证据

产品版本统一读取 `app/pyproject.toml`；默认工作流 `presentation@17`，Skill 修订独立。根目录 `AGENTS.md` 规定每次修改后核对版本与路径。开发由 gpt-6.1-sol 审核优化，gpt-6.1-terra 执行，由宿主实际选模。

## 维护入口

```powershell
python -B -X utf8 workflow/check-project-consistency.py --sync-readmes
python -B -X utf8 workflow/check-project-consistency.py
python -B -X utf8 workflow/package-aippt.py
python -B -X utf8 workflow/check-release-package.py
```

目录索引脚本只更新 README 中的标记区，保留手写说明。覆盖 app/workflow 自维护目录；第三方锁定源码和依赖不改写，运行目录由入口说明。打包自动读取产品版本，不包含用户内容。

## 单页最小验证

研发验证默认最多一页，先本地检查，禁止自动整稿压测、批量返修或续跑。合成输入仍在 [fixtures](fixtures/README.md)，从中只取当前一页及其必要来源。

```powershell
# 默认只预览范围，不创建任务、不调用模型
python -B -X utf8 workflow/check-codex-ppt-live.py --slide P03 --template blue-gold-sail
```

只有用户当前任务授权真实单页调用时才加 `--run`。用户未设置人工预算时不施加请求数、行动轮数或累计活跃时间上限；保留取消、真实错误和未知结果防重复发送。本轮清理不运行真实模型。

确定性检查复用 `python -m pptflow check --project <单页项目>`；需要实际编辑保存时复用 `render --edit-probe` 和已有Office适配器。旧八页专用收集、编辑性和浏览器压测脚本已删除，不重新维护一套测试链。

统一以8080主工作台验收。先运行 `python -B -X utf8 workflow/check-main-workbench.py`，只读核对运行进程、启动源码指纹、版本、路线、Skill正文/工具、模板预览与规则，以及各项目返回的历史任务和步骤读取。脚本拒绝把其他端口当主工作台验收，不发起模型或制作任务。

当前8080核对结果见[主工作台验收记录](evidence/current/main-workbench-acceptance-20261204/README.md)。覆盖当前实现和历史证据读取；不能替代真实模型制作质量验收。

控制中心只读核对已有任务，例如 `node workflow/check-records-browser.cjs http://127.0.0.1:8080/p/<已有制作项目ID> <输出目录>`。脚本拦截非 GET 和外部请求，检查当前执行画布、冻结方法、精确输入输出、台账与视口；选中的任务须有可读取输入输出的操作；未记录的资料、大纲、Skill 或检查关系标记缺项，不创建模型任务。8081 等仅是临时预览，不代替主工作台验收。

## 当前路线

已停止按旧八页案例继续精修。生产模板填充与“整页图像生成后可编辑化”分开评估；当前依据和后续最小问题见 [路线计划](first-draft-quality-plan.md)。私有模板保留，全库标注、自研Agent和缓存专项暂缓。

当前新任务为 `presentation@17`：路线、Skill职责与冻结模板规则已分开。原生模板单页本地证据见 [预处理与单页核对](evidence/current/native-template-preflight-20261204/README.md)。运行主控台提供阶段钻取、服务/模型请求和实际页图对照；本地检查脚本 `check-records-browser.cjs`只读已有任务，不启动制作。

```powershell
# 明确一页及本页原生对象；不调用模型。--render 复用 Office 导图和独立编辑探针。
python -B -X utf8 workflow/check-native-template-fidelity.py --local-page 7 --text "12=原生内容适配" --source <原版PPTX> --output experiments/<本次单页>/result.json --render
python -B -X utf8 workflow/check-main-workbench.py
node workflow/check-records-browser.cjs http://127.0.0.1:8080/p/<已有制作项目ID> tmp/main-workbench-ui
```

两份拟实施文档：[路线一：原生模板填充](../路线一_原生模板填充技术实现文档.md)、[路线二：整页图像生成与可编辑化](../路线二_整页图像生成与可编辑化技术实现文档.md)。包含代码复用、调度、接口、编辑性与单页验证，不代表已接入或已通过真实模型验证。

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
| [check-codex-ppt-live.py](check-codex-ppt-live.py) | Preview one-page validation; --run explicitly uses the workbench memory connection. |
| [check-desktop-save.ps1](check-desktop-save.ps1) | PowerShell 启动或系统集成脚本。 |
| [check-main-workbench.py](check-main-workbench.py) | Read-only acceptance of current source on the main 8080 workbench; no model tasks. |
| [check-native-template-fidelity.py](check-native-template-fidelity.py) | Prove actual generated PPTX retained original design parts, independently of model opinions. |
| [check-project-consistency.py](check-project-consistency.py) | Check product versions and owned-directory guides; refresh inventories with --sync-readmes. |
| [check-records-browser.cjs](check-records-browser.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [check-release-package.py](check-release-package.py) | Isolated package check only; does not replace acceptance on the main 8080 workbench. |
| [check-svg-marker-normalization.cjs](check-svg-marker-normalization.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [check-template-index-browser.cjs](check-template-index-browser.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [check-template-library-browser.cjs](check-template-library-browser.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [cleanup-summary.json](cleanup-summary.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [development-workflow.json](development-workflow.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [first-draft-quality-plan.md](first-draft-quality-plan.md) | 制作路线与最小验证计划 |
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
