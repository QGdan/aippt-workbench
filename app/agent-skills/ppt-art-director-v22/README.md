# ppt-art-director@22

presentation@37 的设计阶段。核对目标页和候选页，选择适配当前内容的组件。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v22` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `22`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 对比实际预览与字体试排，按语义分行并突出决策边界。 |
| [SKILL.md](SKILL.md) | 按真实预览和试排选择原生组件 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
