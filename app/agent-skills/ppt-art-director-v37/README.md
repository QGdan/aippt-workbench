# 关系构图与原生部件适配

presentation@52 的设计方法。references.json 提供案例关系，patterns.json 分配图文区，styles.json 约定色彩、字级、行距和留白。单页创建时由 reader_tasks 和 layout_system 冻结，ppt_compose 读取快照。制作与交付保持独立。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v37` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `37`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [patterns.json](patterns.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [references.json](references.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 按关系组合主次、时间轴或中心分支，适配原生部件和风格，复看整页。 |
| [SKILL.md](SKILL.md) | 关系构图与原生部件适配 |
| [styles.json](styles.json) | 结构化配置、契约或数据；字段定义以文件为准。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
