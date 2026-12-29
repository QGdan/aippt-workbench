# 照片主体保护与原生构图

`presentation@74` 使用 `ppt-art-director@55`。可换图原版上核对主体取景、证据层级和文字容量，其他页面沿用各自路线。工具权限见 `skill.json`，设计指令见 `SKILL.md`。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v55` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `55`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 检查原图和裁切后的可见区域，分清主体保留、事实可见与模板装饰。 |
| [SKILL.md](SKILL.md) | 按照片主体和文字容量选择构图 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
