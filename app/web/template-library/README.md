# template-library

<!-- directory-inventory -->

## 目录、版本与调用

`app/web/template-library` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [business-review/](business-review/README.md) | 子目录职责、文件与调用说明见入口。 |
| [editorial-story/](editorial-story/README.md) | 子目录职责、文件与调用说明见入口。 |
| [editorial_bleed/](editorial_bleed/README.md) | 子目录职责、文件与调用说明见入口。 |
| [presentation_core/](presentation_core/README.md) | 子目录职责、文件与调用说明见入口。 |
| [product-proposal/](product-proposal/README.md) | 子目录职责、文件与调用说明见入口。 |
| [research-defense/](research-defense/README.md) | 子目录职责、文件与调用说明见入口。 |
| [catalog.json](catalog.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [editorial_bleed.png](editorial_bleed.png) | 资源或配置文件。 |
| [editorial_bleed.pptx](editorial_bleed.pptx) | 原生 PowerPoint 资源。 |
| [presentation_core.png](presentation_core.png) | 资源或配置文件。 |
| [presentation_core.pptx](presentation_core.pptx) | 原生 PowerPoint 资源。 |
| [sample-visual.png](sample-visual.png) | 资源或配置文件。 |
| [sample-visual.provenance.json](sample-visual.provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
