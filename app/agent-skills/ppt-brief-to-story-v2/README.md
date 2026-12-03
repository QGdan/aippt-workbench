# ppt-brief-to-story-v2

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-brief-to-story-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-brief-to-story`，修订 `2`。

工具声明：`["generate_outline"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 从主题、受众、时长与用户要求确定听众最终应理解或采取的行动，提炼一条核心叙事。每页承担独立任务，先讲为什么，再讲依据、方案与收束；按实际场景调整而非套固定章数。未知偏好采用合理默认，不新增问卷或审批。 |
| [SKILL.md](SKILL.md) | 目标与叙事 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
