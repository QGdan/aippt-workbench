# ppt-local-refine-v3

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-local-refine-v3` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-local-refine`，修订 `3`。

工具声明：`["read_slide", "revise_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 读取目标页或选区后，按用户要求做最小必要改动。保留未选对象、其他页、样式体系和已有图表数据；字数、层级、位置可以按目标调整。不要为了改一句话重做整稿。修改直接应用到当前文稿，用户仍可手动编辑和撤销。 |
| [SKILL.md](SKILL.md) | 局部改稿 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
