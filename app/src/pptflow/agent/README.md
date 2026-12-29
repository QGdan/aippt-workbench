# agent

指定原版制作由 `production_agent.py` 冻结任务级指令并生成逐页交接。`library_tools.py` 选择同套原页，`marked_materials.py` 检索、核对和验证独立原图，`native_illustration.py` 在声明的原件上生成可编辑示范。`codex_tools.py` 执行技能与工具，`codex_driver.py` 连接本机工作台内存中的制作模型。trace_flow.py 汇总制作指令摘要、蓝图与填充记录，trace_stages.py 根据工具回执关联步骤。版本来源为 `app/pyproject.toml` 与项目工作流文件。

[整稿美术指导](editorial_direction.py)在制作前冻结视觉方向，在候选查找和蓝图中核对证据关系，发布后仅从 Office 提取复核线索。审美自评与阅读判断见 `codex_reviews.py`。

[主管调度](orchestration.py)负责结构化派单、视觉方向、可信合稿及主管质检；[执行会话](chapter_session.py)按工作单裁剪上下文与工具。从 `presentation@78` 起仅在新建首稿时走此入口。@79 将明确声明的固定版面约束传给美术指导与章节工作单。@80 从已有主题和冻结知识提取[设计合同](deck_contract.py)，用[代表页试排](representative_page.py)复用 `PptTools.compile_candidate` 生成实际 PowerPoint 参照，不导入或发布试排稿。

[章节试排](chapter_layout.py)按工单授权单页试排和可编辑源选用；[编辑式构图](editorial_studies.py)按字体实测、来源图比例与共同网格选择可行的阅读路径。@81 的 `ppt_study_page` 不开放发布能力。

`worker_directory.py` 选择章节方法并限制共用工具的适用页，`chapter_session.py` 在 MCP 入口按需提供冻结正文。`trace_flow.py` 区分目录、已返回的方法、实际调用、拒绝和执行失败，旧任务仍读原快照。

[流程图诊断](process_geometry.py)复用实际 DrawingML 对象和同源 Office 文字范围，在 @82 的自由机制图试排、主管选稿与发布质检中提供端点和标签线索。命令行入口保留在 `workflow/process_geometry.py`。

[流程图导出适配](flow_authoring.py)在 @83 自由机制图写页时校准简单单色标记和孤立文本基线；`page_gallery.confirmed_proof` 将成功回执与候选实图、源文件及蓝图版本绑定。

`chapter_data.py` 投影本章来源，暂存映射并在合稿时仅收集成稿实际引用的数据；正式写入由 Office 导入完成。

`codex_driver.py` 保留 CLI 基础能力，按工单投影 AIPPT 自有工具。`native_illustration.py` 只负责通用原件放置；`legacy_illustration.py` 按需回读旧任务的特殊图稿声明，不参与新工单推荐。

<!-- directory-inventory -->

## 目录、版本与调用

任务调度与工具执行；冻结 Skill 修订、追踪服务调用、维护项目事务和恢复状态。

产品版本统一读取 [pyproject.toml](../../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [__init__.py](__init__.py) | Persistent execution shared by the workbench and command-line services. |
| [art_direction.py](art_direction.py) | Reason about evidence, grouping and readable space without a reference target. |
| [capabilities.py](capabilities.py) | Explicit, configuration-specific capability experiments; no startup probes. |
| [chapter_data.py](chapter_data.py) | First-draft worker inputs and chart data held until the single Office import. |
| [chapter_layout.py](chapter_layout.py) | Opt-in editorial studies within one free-layout chapter. Preview is not authoring or publication. |
| [chapter_session.py](chapter_session.py) | One isolated Codex session per resource or chapter assignment, sharing a parent run. |
| [chart_binding.py](chart_binding.py) | Verified, single-frame bindings for a native chart already present in an original slide. |
| [client.py](client.py) | CLI client for the one running workbench, sharing its connections and executor. |
| [codex_context.py](codex_context.py) | Bounded, lossless reads for CLI tool-output limits; no silent truncation. |
| [codex_driver.py](codex_driver.py) | Run local Codex over PPT MCP; provider credentials stay in the workbench. |
| [codex_reviews.py](codex_reviews.py) | Stage/round self-review receipts; observations are distinct from host checks. |
| [codex_tools.py](codex_tools.py) | PPT MCP operations reuse existing deterministic services, not the agent loop. |
| [collaboration.py](collaboration.py) | Identify manual changes by object identity and protect them during continuation. |
| [component_fit.py](component_fit.py) | Measure native component candidates in slide points, then fit the final copy. |
| [component_preview.py](component_preview.py) | Render one content-bearing native component proof without publishing a build. |
| [components.py](components.py) | Frozen cross-family native groups. Donor previews inform selection, never appear on the slide. |
| [content_frame.py](content_frame.py) | Source-verified content frames, empty areas and real native table output. No drawing of a slide. |
| [contour_flow.py](contour_flow.py) | Editable narrative lines beside the union of positioned picture silhouettes. |
| [conversation.py](conversation.py) | Frozen user requirements and public results carried into a linked follow-up run. |
| [cover_preview.py](cover_preview.py) | Compare a cover and a quieter composition using the actual PowerPoint export. |
| [data_mapping.py](data_mapping.py) | Let the model select source cells; read every actual value deterministically. |
| [deck_contract.py](deck_contract.py) | Freeze shared choices once per deck; inspect authored free SVG, never rewrite it. |
| [delivery.py](delivery.py) | Build delivery claims only from saved run and artifact receipts. |
| [design_decision.py](design_decision.py) | Select page-specific design references and record the author's layout judgment. |
| [design_knowledge.py](design_knowledge.py) | Versioned editorial references. Freeze with the job, send only the selected entries. |
| [design_space.py](design_space.py) | Compare content-preserving slot layouts using measured PowerPoint type. |
| [editorial_direction.py](editorial_direction.py) | Freeze a deck-level art direction and critique actual compositions, independently of readability. |
| [editorial_studies.py](editorial_studies.py) | Local, content-preserving editorial studies for independent chapter pages. |
| [evidence_panel.py](evidence_panel.py) | Arrange editable decision rows, donor plates and a source-bound allocation chart. |
| [flow_authoring.py](flow_authoring.py) | Prepare editable flow SVG for native export, without rewriting a path or changing copy. |
| [foreground.py](foreground.py) | Font advances for native foreground layout. PowerPoint owns the final line bounds. |
| [goal.py](goal.py) | Active request and historical decision data contracts. |
| [images.py](images.py) | Generate one illustration and publish its asset and scoped page patch together. |
| [inspection.py](inspection.py) | Read-only workflow discovery and task traces for the visual workbench. |
| [joint_layout.py](joint_layout.py) | Allocate a measured headline metric, native evidence, grouped copy and scene together. |
| [layout_plan.py](layout_plan.py) | Presentation@26: bind a short reading flow to real artwork, not a new slide renderer. |
| [layout_system.py](layout_system.py) | Adapt self-contained native surfaces to measured, content-driven layouts. |
| [legacy_illustration.py](legacy_illustration.py) | Compatibility with pre-84 frozen illustration orders only. Not a production skill. |
| [library_tools.py](library_tools.py) | 按主题检索三库，核对完整原页与素材对象，固定选中的夸克原件和逐页映射。 |
| [marked_materials.py](marked_materials.py) | Search marked pages, then borrow complete embedded pictures with reversible source evidence. |
| [memory.py](memory.py) | Source-linked semantic memory; complete conversation records remain available. |
| [models.py](models.py) | Versioned task contracts shared by direct workbench actions and the goal agent. |
| [modular_layout.py](modular_layout.py) | Content-driven track search and editable assembly for mixed evidence pages. |
| [mutation.py](mutation.py) | Cross-process project serialization and recoverable multi-file publication. |
| [native_art.py](native_art.py) | Bound graphic sets inside authenticated native groups. Changes are reversible. |
| [native_clusters.py](native_clusters.py) | Reflow native decoration layers around new copy without importing sample text. |
| [native_illustration.py](native_illustration.py) | Place a verified independent picture without guessing template-specific behavior. |
| [native_line_style.py](native_line_style.py) | Style only new, typed multi-series lines; preserve editable values and the template frame. |
| [native_template.py](native_template.py) | Fill existing PPTX objects; the original package remains the design authority. |
| [native_text_fit.py](native_text_fit.py) | 夸克原版的文字适配声明和执行。保留图层与字号，按原框换行并让出同组图像范围。 |
| [native_workspace.py](native_workspace.py) | Resolve real template contracts and materialize typed native object requests. |
| [office.py](office.py) | Current-build Office export through the shared task and desktop-session locks. |
| [orchestration.py](orchestration.py) | Supervised first drafts. The parent owns the project; agents exchange work orders, never chats. |
| [page_composition.py](page_composition.py) | Whole-slide decision layouts for native transfers from version 3, in points. |
| [page_gallery.py](page_gallery.py) | PowerPoint candidate gallery, visual comparison and replay of the chosen editable source. |
| [polish.py](polish.py) | Render → targeted visual edits → render again, with durable per-page receipts. |
| [process_geometry.py](process_geometry.py) | Measure flow endpoints against DrawingML geometry and Office ink on the same render. |
| [production.py](production.py) | Workflow-selected production behavior, independent of the web layout. |
| [production_agent.py](production_agent.py) | Per-task presentation instructions, isolated from repository maintenance guidance. |
| [progress.py](progress.py) | Public execution facts derived from durable receipts and stream checkpoints. |
| [proof_review.py](proof_review.py) | Link a visual finding to its revised native proof and preserve editable emphasis. |
| [quality.py](quality.py) | Optional, evidence-bound draft checks; never publish a formal audit. |
| [reader_tasks.py](reader_tasks.py) | Frozen editorial methods and reader intent for presentation@49. |
| [reference_composition.py](reference_composition.py) | Compile frozen case references and actual content into editable PowerPoint candidates. |
| [representative_page.py](representative_page.py) | Render one authored page with the publishing compiler, without importing or publishing a deck. |
| [routes.py](routes.py) | Creation routes and rule provenance, independent from the selected agent driver. |
| [scene_direction.py](scene_direction.py) | Read rendered silhouette contrast and compare whole-page evidence across proofs. |
| [scene_finish.py](scene_finish.py) | Plan clear space for cross-region pictures and apply non-destructive Office effects. |
| [scene_layers.py](scene_layers.py) | Compose separate scene layers and describe rendered balance without ranking aesthetics. |
| [skills.py](skills.py) | Versioned workflow/skill contracts and dispatch over registered product tools. |
| [stage_methods.py](stage_methods.py) | Select only relevant methods from a replaceable workflow, then freeze them. |
| [store.py](store.py) | SQLite task snapshots, durable stages and incremental events. |
| [studio_context.py](studio_context.py) | Focused upstream references and source passages for new studio tasks. |
| [studio_delivery.py](studio_delivery.py) | Host receipts for scoped SVG edits, speaker notes and actual Office exports. |
| [svg_export.py](svg_export.py) | Launch the pinned SVG exporter with local YaHei glyph advances when available. |
| [svg_layout_bounds.py](svg_layout_bounds.py) | Bind @26 free SVG regions to the geometry the real converter actually emitted. |
| [table_lineage.py](table_lineage.py) | Attest source-backed native tables at the template publication boundary only. |
| [template_adaptation.py](template_adaptation.py) | Adapt declared content slots; original PPTX remains the design authority. |
| [tools.py](tools.py) | Registered presentation tools shared by direct and skill-driven agents. |
| [trace_flow.py](trace_flow.py) | Read-only execution views from saved task, provider and Office receipts. |
| [trace_stages.py](trace_stages.py) | Stage views from actual receipts; configured methods are not skill invocations. |
| [type_scale.py](type_scale.py) | Measure Chinese type at slide scale and diagnose editable SVG text before delivery. |
| [upstream_studio.py](upstream_studio.py) | Full upstream authoring resources and native export, with workbench checkpoints. |
| [usage.py](usage.py) | Durable admission of actual provider attempts, including nested tool calls. |
| [vision.py](vision.py) | Optional review of an actual Office-rendered page using the main model. |
| [visual_comparison.py](visual_comparison.py) | Report visible tradeoffs from a rendered page, never an automatic beauty score. |
| [visual_layers.py](visual_layers.py) | Layer isolation, previews and independent Office evidence for generated artwork. |
| [visual_rhythm.py](visual_rhythm.py) | Deck reading cues and placement of local evidence. No template matching or image generation. |
| [workbench.py](workbench.py) | Durable execution of the workbench's existing actions. |
| [worker_directory.py](worker_directory.py) | Per-chapter method discovery, frozen help and a compact, argument-free call ledger. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->

导入稿及原生图表可通过 `ppt_patch` 的 `setStyle` 设置 `showValues` 布尔值；导入稿只改目标图表部件，不改图表数据和内嵌工作簿。未设置时保留旧稿渲染行为。
