# 组合图形与案例风格迁移

presentation@53 的独立设计方法。patterns.json 与 references.json 管理案例布局和阅读线索。styles.json 管理基础风格，languages.json 管理案例的题头、色板和空间节奏。工具读取任务快照，ppt_compose 返回实图和复查线索。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v38` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `38`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [languages.json](languages.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [patterns.json](patterns.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [references.json](references.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 迁移案例视觉语言，重组原生图层，依据整页实图比较和调整。 |
| [SKILL.md](SKILL.md) | 组合图形与案例风格迁移 |
| [styles.json](styles.json) | 结构化配置、契约或数据；字段定义以文件为准。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
