# 把读者问题落到可见证据

对照原页、读者任务与可用版式，交接可指认的位置和未满足的条件。 `presentation@73` 使用 `ppt-art-director@54`。工具声明见 `skill.json`，任务指令见 `SKILL.md`。历史任务继续读取冻结修订。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v54` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `54`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 对照原页、读者任务与可用版式，交接可指认的位置和未满足的条件。 |
| [SKILL.md](SKILL.md) | 把读者问题落到可见证据 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
