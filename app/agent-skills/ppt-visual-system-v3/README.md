# ppt-visual-system-v3

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-visual-system-v3` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-visual-system`，修订 `3`。

工具声明：`["create_deck"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 依据受众、内容和当前主题选择统一字体、颜色、间距与图形语言。优先复用用户已选主题；模板用于表达内容，不代替内容规划。文字须保持原生对象。不要用整页位图模拟可编辑PPT；页面之间有层级和节奏，而不是重复卡片。 |
| [SKILL.md](SKILL.md) | 视觉体系 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
