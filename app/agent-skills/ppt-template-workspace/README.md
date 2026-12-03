# ppt-template-workspace

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-template-workspace` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-template-workspace`，修订 `1`。

工具声明：`["create_deck"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 模板能力拆分为品牌、视觉风格、页面布局和整套文稿模板。按用户材料复用主题和可编辑对象，模板不能覆盖事实或强迫叙事。任意外部PPTX母版融合需专门适配，当前工具不支持时说明边界，不伪称已导入。 |
| [SKILL.md](SKILL.md) | 模板与品牌方法 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
