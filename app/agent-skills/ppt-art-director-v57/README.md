# 整稿美术指导与结构选择

从证据、场景和叙事建立视觉方向，比较构图关系而不是替换皮肤；遵循明确原版约束。 对应 `presentation@76`，任务冻结 `SKILL.md` 和 `skill.json` 的方法与权限。历史任务不回写。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v57` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `57`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 从证据、场景和叙事建立视觉方向，比较构图关系而不是替换皮肤；遵循明确原版约束。 |
| [SKILL.md](SKILL.md) | 整稿美术指导与结构选择 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
