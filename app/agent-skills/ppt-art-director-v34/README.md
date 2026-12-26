# 读者任务与空间排版

设计 @34。主文负责选择与交接，references.json 按已冻结的封面、组件、预算能力提供适配方法。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v34` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `34`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [references.json](references.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 按观众问题选择结构，将原文、限定和字级绑定到实际阅读组，按可用空间试排。 |
| [SKILL.md](SKILL.md) | 读者任务、内容关系与空间排版 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
