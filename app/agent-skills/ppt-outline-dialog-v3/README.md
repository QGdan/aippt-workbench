# ppt-outline-dialog-v3

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-outline-dialog-v3` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-outline-dialog`，修订 `3`。

工具声明：`["revise_outline", "save_outline"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 围绕当前大纲和用户最新消息进行修改。支持增删页、合并、重排、替换重点、改变受众和语气；只改相关部分，保留无关已满意内容和稳定页ID。回答说明具体改了什么，同时返回完整最新大纲。仅讨论时保持大纲不变并回答问题，不把聊天当成发布PPT。 |
| [SKILL.md](SKILL.md) | 对话修改大纲 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
