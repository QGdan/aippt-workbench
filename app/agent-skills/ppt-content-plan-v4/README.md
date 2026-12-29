# 确定主证据和页间变化

`presentation@77` 的策划方法。`skill.json` 登记权限，`SKILL.md` 说明如何按观众动作规划 `artIntent`；不增加审批阶段或自动调用。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-content-plan-v4` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-content-plan`，修订 `4`。

工具声明：`["read_materials", "generate_outline", "revise_outline", "save_outline"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 明确视觉任务、主证据、相邻页的叙事变化，用实际材料指导构图。 |
| [SKILL.md](SKILL.md) | 让主张、证据和转折决定页序 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
