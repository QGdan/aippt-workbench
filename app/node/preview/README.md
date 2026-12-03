# preview

<!-- directory-inventory -->

## 目录、版本与调用

离线浏览器预览生成；实际交付排版以 PowerPoint 导图为准。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [build.cjs](build.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [check.cjs](check.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [render.cjs](render.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [viewer.css](viewer.css) | 界面样式。 |
| [viewer.js](viewer.js) | 浏览器界面与交互逻辑。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
