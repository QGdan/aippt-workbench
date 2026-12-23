# current

本目录保留历史实测与问题台账。最新 1.22 系列的运行、单图标注、原生单页和图库界面核对见[验收记录](../../audit-resolution-1.22.md)。当前开发顺序见[项目评估](../../current-project-assessment.md#后续执行顺序)。历史摘要保留原版号。

<!-- directory-inventory -->

## 目录、版本与调用

`workflow/evidence/current` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [cleanup-acceptance-20261204/](cleanup-acceptance-20261204/README.md) | 子目录职责、文件与调用说明见入口。 |
| [main-workbench-acceptance-20261204/](main-workbench-acceptance-20261204/README.md) | 子目录职责、文件与调用说明见入口。 |
| [native-template-preflight-20261204/](native-template-preflight-20261204/README.md) | 子目录职责、文件与调用说明见入口。 |
| [template-adaptation-20261203/](template-adaptation-20261203/README.md) | 子目录职责、文件与调用说明见入口。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->


## 已清理单页实验的历史结论（2026-12-04）

- 1.15.3：P03 真实模型任务达到当时的 8 次请求限制，状态 attention；产出一页 PPTX、PDF、PowerPoint 页图，Office 检出文字越界和框宽警告，未完成视觉审核或编辑回读。Skill loaded 不等于已调用。
- 1.17.0：P03 真实模型任务以 attention 结束，产出一页并通过结构检查；Office 仍报文字越界及框宽警告，模型未自主修复，未做编辑回读。图像传给模型并获得响应不等于审核通过。
- 早期 console 单页：真实模型任务到当时请求上限后只保存设计与数据绑定；之后由本地脚本补出，不是模型制作成功。长参考分页和数据契约问题促成 1.15.3 上下文收敛。以上实验原项目及重复大文件已清理；这些是历史观察，不是当前版本验收。


## 1.19 真实单页任务摘要

2026-12-04 在 8080 使用 `presentation@17`，基于两份资料和已保存大纲执行一次 P03 制作，未人工补页。任务约 112 秒，实际供应商收据为 11 次模型请求、190400 tokens；四个制作 Skill 有成功调用绑定。16 次外部 MCP 调用包括 15 次 wrapper 和一次直接 context；11 个 wrapper 成功、4 次失败（3 次工具权限不匹配、1 次数据单位不符合来源），失败记录保留，不将内部子操作重复计算为外部调用。

该任务产出一页 PPTX、PDF 与 PowerPoint 页图；结构和 Office 检查通过，当前交付审核无阻塞项。图表绿色数值标签靠近红线仍有视觉优化空间。尚未从零生成大纲，未完成独立视觉/事实审查和编辑、保存、重开验证，不能据此宣称整稿或完整编辑性验收通过。智能体审核原文误称无真实模型请求，以供应商收据的 11 次为准。

完整请求、项目和 PPT 仅保留本机 `experiments/codex-auto-one-page-1.19.0-20261204/` 与对应项目目录，不提交仓库。


## 1.20.2 单页精修验证摘要

在 8080 使用当前配置的工作台主模型和本地 Codex 驱动，对独立复制的一页现有 PPTX 执行定向改稿。`ppt-deck-editor@6` 有实际派发与子工具调用证据；任务删除一个低清图片对象并调整其余图片位置，PPTX、PDF 与 PowerPoint 页图已生成，结构与 Office 检查通过。前后对照确认其余三张原图片字节及备注保持；单页前后图经人工查看。该验证不代表整稿视觉精修或其他页面验收。

普通 improve 的发布当前性只读接口目前标记“未验证”；本次另独立核对项目快照、构建 PPTX、Office 源及检查收据同版。8080 的只读浏览器检查确认该任务的 Skill 显式关系、父子步骤和输入输出可查看。完整用户资料、原稿、运行日志及图片仅保留本机，不随源码发布。
