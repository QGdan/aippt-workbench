# 让主张、证据和转折决定页序

从观众问题出发，明确每页非重复的叙事任务与适合的视觉证据。 对应 `presentation@76`，任务冻结 `SKILL.md` 和 `skill.json` 的方法与权限。历史任务不回写。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-content-plan-v3` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-content-plan`，修订 `3`。

工具声明：`["read_materials", "generate_outline", "revise_outline", "save_outline"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 从观众问题出发，明确每页非重复的叙事任务与适合的视觉证据。 |
| [SKILL.md](SKILL.md) | 让主张、证据和转折决定页序 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
