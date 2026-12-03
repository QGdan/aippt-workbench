# ppt-outline-finalize-v2

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-outline-finalize-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-outline-finalize`，修订 `2`。

工具声明：`["save_outline", "generate_outline"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 检查大纲是否覆盖用户明确要求、页数和逻辑是否一致、重要来源是否保留。仅整理真实存在的问题，不新增固定审核门槛、质量分数或人工签字。生成PPT时使用用户当前看到的那一版大纲，明确保留页序、标题和要点，不重新策划一套不同内容。 |
| [SKILL.md](SKILL.md) | 大纲整理 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
