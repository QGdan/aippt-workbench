# ppt-image-plan-v3

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-image-plan-v3` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-image-plan`，修订 `3`。

工具声明：`["generate_image", "create_deck"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 先判断内容是否需要图像、图标或结构图。配图不承载需要精确编辑的主要文字与数字。生成图片需使用独立生图连接，明确用途、构图和无文字要求；记录来源。结构关系优先原生形状与连线，不为装饰反复生图。 |
| [SKILL.md](SKILL.md) | 配图与结构图 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
