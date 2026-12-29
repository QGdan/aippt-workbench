# 页面蓝图与版式观察

`presentation@82` 的 `ppt-brief-layout@1`（`design`）。核对原页与目标页对应关系，向制页方法交接逐页蓝图修订，不承担原件检索。

按目录用 `ppt_skill_help` 加载方法，再经 `ppt_invoke_skill` 调用 `ppt_save_design`、`ppt_template_view`。`ppt_context` 可直接读取。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-brief-layout-v1` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-brief-layout`，修订 `1`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 按读者问题和证据确定本章阅读顺序，将视觉角色落实到获准对象。 |
| [SKILL.md](SKILL.md) | 页面蓝图与版式观察 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
