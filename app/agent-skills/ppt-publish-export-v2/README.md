# ppt-publish-export-v2

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-publish-export-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-publish-export`，修订 `2`。

工具声明：`["build_preview", "render_office"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 输出当前稿的可编辑PPTX与预览，用户请求PDF时再运行实际导出。核对产物对应当前页数和修订，保留图片与原生对象。区分已经生成的格式和未导出的格式。用户生成后直接进入编辑器，不创建额外签字步骤。 |
| [SKILL.md](SKILL.md) | 编译与导出 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
