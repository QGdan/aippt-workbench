# ppt-page-layout-v2

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-page-layout-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-page-layout`，修订 `2`。

工具声明：`["create_deck", "revise_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [method.json](method.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 每页先确定信息关系和阅读顺序，再选择合适布局。定量比较用图表、二维事实用表格、流程与关系用结构图；纯文字页应简洁而非强加装饰。保持边缘对齐、清晰层级和可读字号。使用平台实际支持的原生对象和布局，保证网页可继续编辑。 |
| [SKILL.md](SKILL.md) | 页面编排 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
