# 根据导出图逐页记录问题

分别记录视觉证据与文件检查结果，不将同一问题的两个视角计为两处独立缺陷。 由 ppt-deliver@10 在 presentation@72 使用。工具声明在 skill.json，任务方法在 SKILL.md。既有任务沿用冻结修订。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-deliver-v10` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-deliver`，修订 `10`。

工具声明：`["build_preview", "inspect_build", "render_office", "read_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 分别记录视觉证据与文件检查结果，不将同一问题的两个视角计为两处独立缺陷。 |
| [SKILL.md](SKILL.md) | 根据导出图逐页记录问题 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
