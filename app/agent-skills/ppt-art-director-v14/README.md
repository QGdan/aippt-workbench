# ppt-art-director@14

presentation@27 使用此修订。在冻结版式内权衡构图，指定焦点、证据和必要限定。将文字组的主句和补充说明绑定到真实对象。 工具权限沿用 @13。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v14` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `14`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 在冻结版式内权衡构图，指定焦点、证据和必要限定。将文字组的主句和补充说明绑定到真实对象。 |
| [SKILL.md](SKILL.md) | 决定视觉焦点与信息主次 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
