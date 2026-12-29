# 代表章派单与实图裁决

`presentation@80` 使用 `ppt-supervisor@2`。优先选择能检验整稿视觉语言的正文页，从真实试排区分可继承关系和不可复制的缺陷。只返回结构化决策，不开放制作工具。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-supervisor-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-supervisor`，修订 `2`。

工具声明：`["read_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 优先选择能检验整稿视觉语言的正文页，从真实试排区分可继承关系和不可复制的缺陷。 |
| [SKILL.md](SKILL.md) | 代表章派单与实图裁决 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
