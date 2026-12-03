# deck-image

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/deck-image` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `deck-image`，修订 `1`。

工具声明：`["read_slide", "generate_image"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 按目标使用独立生图模型生成插图，在指定页面新增或替换独立图片对象，保留文字、数据和其他页面。 |
| [SKILL.md](SKILL.md) | 生成与放置插图 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
