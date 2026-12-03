# design-library

<!-- directory-inventory -->

## 目录、版本与调用

`app/web/design-library` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [clay.png](clay.png) | 资源或配置文件。 |
| [clay.pptx](clay.pptx) | 原生 PowerPoint 资源。 |
| [cobalt.png](cobalt.png) | 资源或配置文件。 |
| [cobalt.pptx](cobalt.pptx) | 原生 PowerPoint 资源。 |
| [forest.png](forest.png) | 资源或配置文件。 |
| [forest.pptx](forest.pptx) | 原生 PowerPoint 资源。 |
| [presentation-core.pptx](presentation-core.pptx) | 原生 PowerPoint 资源。 |
| [previews.json](previews.json) | 结构化配置、契约或数据；字段定义以文件为准。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
