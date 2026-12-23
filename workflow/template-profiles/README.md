# template-profiles

绿金图文试验按完整原件哈希、页号、图片 ID 和各组标题/正文 ID 绑定，供 [单页工具](../try-template-reuse.py) 读取。第 7 页包含实测后的标题宽度及正文颜色调整。其他候选只做预选。现行工作台的私有模板包不受影响。

<!-- directory-inventory -->

## 目录、版本与调用

`workflow/template-profiles` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [blue-gold-sail.json](blue-gold-sail.json) | 蓝金扬帆原版模板：母版、渐变与图片保持；仅适配声明的标题、文字和内容占位区，可制作原生图表、表格、复杂关系图。明确选择后使用Codex驱动；全库标注暂停。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
