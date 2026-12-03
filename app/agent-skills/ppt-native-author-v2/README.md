# ppt-native-author-v2

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-native-author-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-native-author`，修订 `2`。

工具声明：`["create_deck"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 将当前大纲转成可编辑原生页面，保留逐页ID、顺序、标题和关键要点。可调用平台编译工具或独立python-pptx基础工具。图片作为独立图片，文字、形状、表格和图表保持原生；不把预览截图当成最终对象。工具返回成功后再报告实际产物。 |
| [SKILL.md](SKILL.md) | 原生制作 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
