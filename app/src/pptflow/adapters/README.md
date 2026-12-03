# adapters

<!-- directory-inventory -->

## 目录、版本与调用

将 SVG、PPTX 等外部对象转换到原生 PPT 编译链，保留映射与资源。

产品版本统一读取 [pyproject.toml](../../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [pptx_import/](pptx_import/README.md) | 子目录职责、文件与调用说明见入口。 |
| [svg/](svg/README.md) | 子目录职责、文件与调用说明见入口。 |
| [__init__.py](__init__.py) | Adapters for the fixed external conversion tools. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
