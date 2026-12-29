# ppt-native-fill-v2

仅填获准文字和图片框。已交给宿主放置的原件不能重复插入，不从主题推测变体。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-native-fill-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-native-fill`，修订 `2`。

工具声明：`["create_deck", "read_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 沿用选定原页、已定稿文字与指定图框，只填获准的剩余内容。 |
| [SKILL.md](SKILL.md) | 原版模板适配 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
