# 2026-12-04 清理与只读界面核对

现有 1.19 单页任务，8080 主工作台；本轮无模型或 Office 调用、无业务写入。`browser-check.json` 保存检查结果。2 个资料和 1 个大纲同图，4 个当前任务 Skill 与保存方法一致；11 条显式 Skill 关系，44 个可见节点无重叠，84 条绘制路径有效，包含 11 条由收据 childStep 确定的包装器父子关系。输入、输出与真实缺失输出均对应步骤收据；调用台账已打开并核对。该任务没有检查节点，故此项未覆盖；包装器父子关系仅从保存的 childStep 收据生成，最终数量以正式浏览器报告为准。

修复前打开调用台账时，390px 视口的文档宽度为 571px：`.ops-ledger-disclosure` 因网格项最小宽度被宽表格撑开。`overflow-390.png` 保留修复前截图。对网格项设置 `min-width:0` 后，CSS 注入预验文档宽度恢复为 390px，宽表格在自身容器滚动。更新后的 8080 正式检查通过：1600px 与 390px 均无文档横向溢出，右侧检查器存在；表格内部的宽行保留容器内横向滚动。完整结果见 `browser-check.json`。

[清理清单与字节数](../../../cleanup-summary.json)记录确认删除路径；保留用户项目、最新单页任务、模板证据和冻结驱动。

<!-- directory-inventory -->

## 目录、版本与调用

`workflow/evidence/current/cleanup-acceptance-20261204` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../../../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [browser-check.json](browser-check.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [main-workbench.json](main-workbench.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [overflow-390.png](overflow-390.png) | 资源或配置文件。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
