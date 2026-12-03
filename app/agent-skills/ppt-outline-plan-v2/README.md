# ppt-outline-plan-v2

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-outline-plan-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-outline-plan`，修订 `2`。

工具声明：`["generate_outline"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 输出可直接制作的逐页大纲：标题、页面目标、3至6个必要要点、可选视觉建议、讲稿提示、资料来源。页数和重点遵循用户要求。标题清楚表达本页意思，内容不重复；封面和结尾也应服务叙事。不在本阶段硬编码像素坐标，不生成整套PPT。 |
| [SKILL.md](SKILL.md) | 逐页大纲 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
