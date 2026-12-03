# ingest

<!-- directory-inventory -->

## 目录、版本与调用

资料解析为带来源与真实定位的结构化块，供策划和事实回查。

产品版本统一读取 [pyproject.toml](../../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [__init__.py](__init__.py) | Import real materials while keeping source bytes and original coordinates. |
| [documents.py](documents.py) | Local text/Markdown, DOCX and PPTX intake with original paragraph/page locations. |
| [models.py](models.py) | Explicit source selections and provider-to-original page bindings. |
| [pdf.py](pdf.py) | Local PDF extraction and explicit, hash-bound OCR imports in original page coordinates. |
| [service.py](service.py) | One immutable parse run; publish a fully validated project in one file replacement. |
| [tabular.py](tabular.py) | Read strings and cell addresses first; numeric interpretation requires an explicit mapping. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
