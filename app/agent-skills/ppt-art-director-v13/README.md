# ppt-art-director@13

为 `presentation@26` 的设计阶段提供布局方法，工具权限沿用 @12。旧 @25 仍读取 @12；详例留在项目验收文档，不作为制作模型的答案提示。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v13` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `13`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 在冻结大纲后，为原版换内容、增删前景或独立自由构图规划信息主次、阅读顺序和可执行的页面布局。 |
| [SKILL.md](SKILL.md) | 首稿版式设计：先决定让人看见什么 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
