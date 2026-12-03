# svg

<!-- directory-inventory -->

## 目录、版本与调用

`app/src/pptflow/adapters/svg` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [__init__.py](__init__.py) | Versioned, traceable SVG conversion; conversion alone is not visual approval. |
| [vendor_worker.py](vendor_worker.py) | Fresh-process entry point for the pinned SVG engine. Never patches upstream files. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
