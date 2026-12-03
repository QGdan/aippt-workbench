# deck-export

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/deck-export` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `deck-export`，修订 `1`。

工具声明：`["render_office"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 按目标生成同版 PDF 与逐页 PNG，核对真实导出和已记录的文字边界，保留用户 Office 会话。 |
| [SKILL.md](SKILL.md) | PDF 与 Office 导出 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
