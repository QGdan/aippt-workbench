# ppt-art-director@26

presentation@41 的设计阶段。核对目标页和候选页，选择适配当前内容的组件。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v26` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `26`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 单页按需读取资料，优先强调审批边界和关键阈值。 |
| [SKILL.md](SKILL.md) | 按审批边界选择重点并复看 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
