# 跨区构图与图层精修

设计 @43 由 presentation@58 调用。组织方法见 SKILL.md 和 workflow/first-draft-quality-plan.md 的 design-58。motifs.json 存放经实图确认的几何含义。patterns、references、styles、languages 保留为分区与风格工具，运行时不联网。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v43` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `43`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [languages.json](languages.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [motifs.json](motifs.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [patterns.json](patterns.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [references.json](references.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 从文字实测与可见轮廓分配空间，比较跨区与分区稿，依据实图收放主体和修整边缘。 |
| [SKILL.md](SKILL.md) | 跨区构图与图层精修 |
| [styles.json](styles.json) | 结构化配置、契约或数据；字段定义以文件为准。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
