# ppt-deliver@7

presentation@28 使用此修订。对照同一发布版本的 PowerPoint 整页和文字实测，分别记录阅读效果、事实与工程问题。工具权限沿用 @6。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-deliver-v7` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-deliver`，修订 `7`。

工具声明：`["build_preview", "inspect_build", "render_office", "read_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 对照同一发布版本的 PowerPoint 整页和文字实测，分别记录阅读效果、事实与工程问题。 |
| [SKILL.md](SKILL.md) | 核对实图与可编辑成品 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
