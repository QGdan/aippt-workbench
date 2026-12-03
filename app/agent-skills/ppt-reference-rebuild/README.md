# ppt-reference-rebuild

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-reference-rebuild` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-reference-rebuild`，修订 `1`。

工具声明：`["create_deck", "revise_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 区分按参考图重建与保留原生文稿的局部美化。重建应分层表示文字、图片和几何，而不是仅贴整页图；美化应保留用户指定内容、页序和重点。仅在有参考材料且用户要求时使用，复杂未知对象说明保真边界。 |
| [SKILL.md](SKILL.md) | 参考页与美化方法 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
