# ppt-deliver@8

presentation@29 使用此修订。据发布原图和 Office 边界记录生产者自查，独立读图由用户另行触发。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-deliver-v8` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-deliver`，修订 `8`。

工具声明：`["build_preview", "inspect_build", "render_office", "read_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 据发布原图和 Office 边界记录生产者自查，独立读图由用户另行触发。 |
| [SKILL.md](SKILL.md) | 分开记录自查与独立意见 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
