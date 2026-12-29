# 按实际发布图回答读者问题

对照本次页图和读者任务，区分能复述文字与能指出证据。 `presentation@73` 使用 `ppt-deliver@11`。工具声明见 `skill.json`，任务指令见 `SKILL.md`。历史任务继续读取冻结修订。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-deliver-v11` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-deliver`，修订 `11`。

工具声明：`["build_preview", "inspect_build", "render_office", "read_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 对照本次页图和读者任务，区分能复述文字与能指出证据。 |
| [SKILL.md](SKILL.md) | 按实际发布图回答读者问题 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
