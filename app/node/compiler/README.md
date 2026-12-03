# compiler

<!-- directory-inventory -->

## 目录、版本与调用

PptxGenJS 原生对象写出，由 Python compiler.build_project 调用。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [build.cjs](build.cjs) | Node 工具或编译实现，由宿主脚本调用。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
