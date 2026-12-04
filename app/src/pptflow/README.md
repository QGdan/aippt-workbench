# pptflow

<!-- directory-inventory -->

## 目录、版本与调用

Python 服务与 CLI：资料导入、规划、Agent 调度、PPT 制作、Office 导图和交付。入口 cli.py / workbench.py。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [adapters/](adapters/README.md) | 子目录职责、文件与调用说明见入口。 |
| [agent/](agent/README.md) | 子目录职责、文件与调用说明见入口。 |
| [audit/](audit/README.md) | 子目录职责、文件与调用说明见入口。 |
| [contracts/](contracts/README.md) | 子目录职责、文件与调用说明见入口。 |
| [ingest/](ingest/README.md) | 子目录职责、文件与调用说明见入口。 |
| [pipeline/](pipeline/README.md) | 子目录职责、文件与调用说明见入口。 |
| [planning/](planning/README.md) | 子目录职责、文件与调用说明见入口。 |
| [providers/](providers/README.md) | 子目录职责、文件与调用说明见入口。 |
| [revision/](revision/README.md) | 子目录职责、文件与调用说明见入口。 |
| [__init__.py](__init__.py) | Editable PowerPoint production tools. |
| [__main__.py](__main__.py) | Python 模块初始化或共享声明。 |
| [checks.py](checks.py) | Reusable, model-free presentation checks. Never edit or launch Office. |
| [cli.py](cli.py) | CLI and browser workbench share the same project services. |
| [compiler.py](compiler.py) | Compile native objects, bind connectors, and commit isolated build records. |
| [design_library.py](design_library.py) | Editable page compositions. A style changes roles, not the source's meaning. |
| [editor.py](editor.py) | Native editor history and page operations over the shared project writer. |
| [layouts.py](layouts.py) | Instantiate versioned role templates into the existing DeckSpec contract. |
| [mcp.py](mcp.py) | Minimal stdio MCP adapter for a workbench-owned PPT tool session. |
| [native.py](native.py) | Small python-pptx toolbox for interchangeable Skill and workflow runners. |
| [office_bridge.py](office_bridge.py) | Import editable objects while retaining the original PPTX as the export authority. |
| [preview.py](preview.py) | Build an offline browser preview from a frozen, hash-checked build. |
| [runtime.py](runtime.py) | Resolve external tools through one configuration, without starting Office. |
| [runtime_identity.py](runtime_identity.py) | Read-only startup/source identity; never include provider settings or credentials. |
| [settings.py](settings.py) | Non-secret application preferences and a separate image-provider session. |
| [template_index.py](template_index.py) | External template references: small previews and annotations, never whole PPT libraries. |
| [template_inventory.py](template_inventory.py) | Pair preview images with PPT references without opening any PPT bytes. |
| [template_library.py](template_library.py) | Project-owned design packs; the upstream vendor and agent tools stay independent. |
| [workbench.py](workbench.py) | Loopback browser entry point for one existing or newly initialized project. |
| [workbench_ai.py](workbench_ai.py) | AIPPT model requests and server-side edit scope. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
