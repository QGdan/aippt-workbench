# 按读者任务核实候选原页

查找能证明具体动作、条件和差异的画面，在绑定前说明依据和缺口。 `presentation@73` 使用 `ppt-resources@6`。工具声明见 `skill.json`，任务指令见 `SKILL.md`。历史任务继续读取冻结修订。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-resources-v6` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-resources`，修订 `6`。

工具声明：`["read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 查找能证明具体动作、条件和差异的画面，在绑定前说明依据和缺口。 |
| [SKILL.md](SKILL.md) | 按读者任务核实候选原页 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
