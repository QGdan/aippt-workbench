# ppt-content-plan@2

从 `ppt-content-plan@1` 派生。组织逐页大纲，区分观众内容与 `notes` 中的原稿和补充说明。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-content-plan-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-content-plan`，修订 `2`。

工具声明：`["read_materials", "generate_outline", "revise_outline", "save_outline"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 逐页组织主题事实与叙事，将来源和说明写入演讲者讲稿。 |
| [SKILL.md](SKILL.md) | 资料与大纲 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
