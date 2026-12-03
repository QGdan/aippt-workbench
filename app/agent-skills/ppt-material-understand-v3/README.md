# ppt-material-understand-v3

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-material-understand-v3` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-material-understand`，修订 `3`。

工具声明：`["read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 先建立主题、事实、数据、限制与可用图片清单，再提炼能支持演示目标的内容。区分来源明确的事实、推断与建议。图表只采用实际数据；引用要能回到已上传来源。资料不足时允许明确说明的内容型初稿，不捏造结果或外部出处。 |
| [SKILL.md](SKILL.md) | 资料理解 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
