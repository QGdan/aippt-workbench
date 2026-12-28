# 让设计蓝图直接对应原生画面

明确图文证据位置和蓝图必填字段的层级，消除逐页协议歧义。 由 ppt-art-director@53 在 presentation@72 使用。工具声明在 skill.json，任务方法在 SKILL.md。既有任务沿用冻结修订。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v53` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `53`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 明确图文证据位置和蓝图必填字段的层级，消除逐页协议歧义。 |
| [SKILL.md](SKILL.md) | 让设计蓝图直接对应原生画面 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
