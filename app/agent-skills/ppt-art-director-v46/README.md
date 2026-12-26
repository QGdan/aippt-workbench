# 主视觉与数据证据协同构图

设计 @46 由 presentation@61 调用。组织方法见 SKILL.md 和 workflow/first-draft-quality-plan.md 的 design-61。motifs.json 存放经实图确认的几何含义。patterns、references、styles、languages 保留为分区与风格工具，运行时不联网。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v46` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `46`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [languages.json](languages.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [motifs.json](motifs.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [patterns.json](patterns.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [references.json](references.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 从读者问题决定数字、图表、原生组件与场景的空间分配，复核接触关系、证据顺序和全稿一致性。 |
| [SKILL.md](SKILL.md) | 主视觉与数据证据协同构图 |
| [styles.json](styles.json) | 结构化配置、契约或数据；字段定义以文件为准。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
