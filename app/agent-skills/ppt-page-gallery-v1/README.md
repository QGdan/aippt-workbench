# 单页构图候选

`presentation@82` 的 `ppt-page-gallery@1`（`design`）。限单页整稿的候选构图。多页自由正文试排仍用 `ppt-chapter-layout@1`，两种回执不可互换。

按目录用 `ppt_skill_help` 加载方法，再经 `ppt_invoke_skill` 调用 `ppt_compose`。`ppt_context` 可直接读取。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-page-gallery-v1` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-page-gallery`，修订 `1`。

工具声明：`["create_deck", "read_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 用真实文案和已登记素材生成整页候选，以实图比较阅读路径，交主管选稿。 |
| [SKILL.md](SKILL.md) | 单页构图候选 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
