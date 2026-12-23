# ppt-upstream-author@11

从 `ppt-upstream-author@10` 派生。模板和 SVG 写页时保留原稿，按需用 `speakerNotesAppend` 追加新说明。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-upstream-author-v11` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-upstream-author`，修订 `11`。

工具声明：`["create_deck", "generate_image", "read_slide", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 按蓝图制作自然准确的观众页面，用 speakerNotesAppend 补充对应页演讲者讲稿。 |
| [SKILL.md](SKILL.md) | 按路线制作 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
