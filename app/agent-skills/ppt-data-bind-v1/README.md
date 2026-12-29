# 事实数据绑定

`presentation@82` 的 `ppt-data-bind@1`（`production`）。只登记原表选区，后续由制页方法使用数据集标识，不在此生成图表。

按目录用 `ppt_skill_help` 加载方法，再经 `ppt_invoke_skill` 调用 `ppt_map_data`。`ppt_context` 可直接读取。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-data-bind-v1` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-data-bind`，修订 `1`。

工具声明：`["read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 用原表坐标登记可追溯数据集，保留分类、单位和报告期。 |
| [SKILL.md](SKILL.md) | 事实数据绑定 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
