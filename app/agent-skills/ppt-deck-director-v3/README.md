# 以设计合同组织全稿与代表页

`presentation@80` 使用 `ppt-deck-director@3`。根据代表页、模板权限与真实证据决定可迁移的设计动作、章节变化和例外。只返回结构化决策，不开放制作工具。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-deck-director-v3` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-deck-director`，修订 `3`。

工具声明：`["read_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 根据代表页、模板权限与真实证据决定可迁移的设计动作、章节变化和例外。 |
| [SKILL.md](SKILL.md) | 以设计合同组织全稿与代表页 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
