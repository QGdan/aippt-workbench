# template-library

本目录维护现行发布入口与上游版式参考。四个退役旧包的已发布资产移至镜像归档，旧任务 URL 维持，由宿主从归档读取；四套自制包与旧样张下载继续退出当前选型入口。归档边界见[历史入口](../../../archive/README.md)。当前默认自由构图，夸克原版仍可选；资源角色见[模板说明](../../docs/template-packs.md)。

<!-- directory-inventory -->

## 目录、版本与调用

现行发布入口与上游版式参考。四套退役包的历史资产由宿主从镜像归档读取，旧 URL 维持；归档不生成正文索引。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [editorial_bleed/](editorial_bleed/README.md) | 子目录职责、文件与调用说明见入口。 |
| [presentation_core/](presentation_core/README.md) | 子目录职责、文件与调用说明见入口。 |
| [catalog.json](catalog.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [editorial_bleed.png](editorial_bleed.png) | 资源或配置文件。 |
| [editorial_bleed.pptx](editorial_bleed.pptx) | 原生 PowerPoint 资源。 |
| [presentation_core.png](presentation_core.png) | 资源或配置文件。 |
| [presentation_core.pptx](presentation_core.pptx) | 原生 PowerPoint 资源。 |
| [sample-visual.png](sample-visual.png) | 资源或配置文件。 |
| [sample-visual.provenance.json](sample-visual.provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
