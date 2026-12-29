# pptflow

`annotations.py` 从 dots 暂存库只读查询任务和标注，不加载执行器。

`template_overview.py` 校验并登记完整总览，保留旧配图及人工记录。

`template_review.py` 处理本地候选对照、复核决定、撤销和版本失效。

`template_sources.py` 按原件版本关联套系、页面、对象、模块和图像证据。

`preview_profile.py` 对本机预览测量色系、明暗和像素尺寸，独立复用测量结果。

`quark_gallery.py` 将原件目录与现有预览索引关联，仅按所选文稿读取已匹配的图片。

`quark_runtime.py` 只在选定单份资源后取件，核对总览哈希，生成独立页图、原生文字声明和可复用的本机私有包。

`template_match.py` 根据大纲和关联素材推荐同套候选。工作台用 `POST /api/template-match` 预览，任务提交时重新核对并冻结版式与图片。

[照片取景](photo_crop.py)负责来源图片绑定、归一化主体区域、预览和原生裁切。由大纲保存、模板匹配和原版写入共用。

`new_document.py` 从已保存大纲派生独立文稿并复用请求回执。`production_scope.py` 隔离文稿和任务适配目录、临时文件，不更改全局资源根。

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
| [annotations.py](annotations.py) | Read committed dots annotations without loading the worker or taking a job. |
| [checks.py](checks.py) | Reusable, model-free presentation checks. Never edit or launch Office. |
| [cli.py](cli.py) | CLI and browser workbench share the same project services. |
| [compiler.py](compiler.py) | Compile native objects, bind connectors, and commit isolated build records. |
| [design_library.py](design_library.py) | Editable page compositions. A style changes roles, not the source's meaning. |
| [editor.py](editor.py) | Native editor history and page operations over the shared project writer. |
| [layouts.py](layouts.py) | Instantiate versioned role templates into the existing DeckSpec contract. |
| [mcp.py](mcp.py) | Minimal stdio MCP adapter for a workbench-owned PPT tool session. |
| [narrative_layout.py](narrative_layout.py) | Source-bound native narrative groups plus ONE proven empty strip for their qualifications. |
| [native.py](native.py) | Small python-pptx toolbox for interchangeable Skill and workflow runners. |
| [new_document.py](new_document.py) | Start a separate editable document from the saved outline, not from the current deck. |
| [office_bridge.py](office_bridge.py) | Import editable objects while retaining the original PPTX as the export authority. |
| [photo_crop.py](photo_crop.py) | Native photo crop planning. Coordinates refer to the registered image, not the slide. |
| [preview.py](preview.py) | Build an offline browser preview from a frozen, hash-checked build. |
| [preview_profile.py](preview_profile.py) | 从本机缓存预览提取色系、明暗分布和像素尺寸，按图片哈希复用。 |
| [production_scope.py](production_scope.py) | Per-project template overlays and per-run scratch space. Never register production inputs globally. |
| [quark_gallery.py](quark_gallery.py) | 夸克模板图库。按本地快照检索，用户指定的唯一配图才通过官方工具读取。 |
| [quark_runtime.py](quark_runtime.py) | Materialize one selected Quark deck and its verified PowerPoint page previews. |
| [resource_labels.py](resource_labels.py) | 只读接收已经封存的视觉证据。按原件和页框核对，在资源库内增量更新检索字段。 |
| [resource_library.py](resource_library.py) | 三库检索、出处与预览。工作台只按登记的编号读取，不接受浏览器传入文件路径。 |
| [resource_native.py](resource_native.py) | 按源文件及原页核对对象树、制作包槽位和指定跨套组件。 |
| [runtime.py](runtime.py) | Resolve external tools through one configuration, without starting Office. |
| [runtime_identity.py](runtime_identity.py) | Read-only startup/source identity; never include provider settings or credentials. |
| [settings.py](settings.py) | Non-secret application preferences and a separate image-provider session. |
| [template_index.py](template_index.py) | External template references: small previews and annotations, never whole PPT libraries. |
| [template_inventory.py](template_inventory.py) | Pair preview images with PPT references without opening any PPT bytes. |
| [template_library.py](template_library.py) | Project-owned design packs; the upstream vendor and agent tools stay independent. |
| [template_match.py](template_match.py) | Match saved outline pages to local native layouts, then freeze the chosen family. |
| [template_overview.py](template_overview.py) | 登记经原件和页码校验的 PowerPoint 总览，保留商品图与原有人工决定。 |
| [template_review.py](template_review.py) | 单条配图复核。按稳定资源与版本保存本地证据和可撤销结论，保留原始匹配。 |
| [template_sources.py](template_sources.py) | 统一原件、套系、单页、声明模块与原生预览的来源，保留原件版本。 |
| [workbench.py](workbench.py) | Loopback browser entry point for one existing or newly initialized project. |
| [workbench_ai.py](workbench_ai.py) | AIPPT model requests and server-side edit scope. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
