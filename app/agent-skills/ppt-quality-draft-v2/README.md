# ppt-quality-draft-v2

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-quality-draft-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-quality-draft`，修订 `2`。

工具声明：`["inspect_build", "review_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 按具体问题检查文字截断、重叠、文件结构和图表表达，仅修复发现的问题。模型视觉意见与人工核验分开。没有要求时不强制视觉模型或正式审核；不设置固定测试数量、逐阶段审批或虚构通过结论。 |
| [SKILL.md](SKILL.md) | 制作检查 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
