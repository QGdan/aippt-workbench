# tests

`test_template_match_integration.py` 以本地单页核对原版推荐、手选、讲稿、图片和 PowerPoint 导出。需要本机私有原件和 Office。仅设置 `PPTFLOW_KEEP_TEMPLATE_SAMPLE=1` 时保留本机样稿。

`test_editorial_direction.py` 用现有合成业务输入检查内容与版式选择、两种原图构图和设计判断分离，不代表真实审美验收。

[主管与工单测试](test_orchestration.py)覆盖顺序、工作单越权、缓存复用、空分组与未知请求防重发，不调用真实模型。[合同测试](test_deck_contract.py)核对色义、字号与原版例外；[跨章取图测试](test_chapter_reference.py)通过 MCP 适配器核对图片内容和授权边界。

[章节试排](test_chapter_layout.py)验证工作单权限、源文件选用、过期保护及代表图复用；[编辑式构图](test_editorial_studies.py)检查字体、分行、比例和阅读组边界。本地测试与真实模型评价分开记录。

`test_skill_catalog_trace.py` 核对 @82 方法边界、共享写页工具的逐页分配、按需加载、会话隔离和调用状态，不访问模型。

[流程图试排测试](test_process_signals.py)使用可编辑菱形与连接线检查箭头落点、文字相交和 Office 来源一致性，不请求模型、不启动 Office。

`test_process_signals.py` 也检查同一箭头标记跨颜色复用时不污染原标记、孤立单行适配和失败后的候选交接。

`test_production_isolation.py` 在临时目录核对文稿派生、角色目录、局部适配和发布前数据隔离，不调用模型。

<!-- directory-inventory -->

## 目录、版本与调用

按功能保留的可复用测试；针对本次改动选择检查，不要求每轮全量回归。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [fixtures/](fixtures/README.md) | 子目录职责、文件与调用说明见入口。 |
| [svg_fixture.py](svg_fixture.py) | Generate small SVG conversion fixtures in a temporary project, without old work/ artifacts. |
| [test_agent_controls.py](test_agent_controls.py) | Control requests stop future work while preserving admitted operations and receipts. |
| [test_agent_conversation.py](test_agent_conversation.py) | Bounded previews preserve frozen full history and retrieve only ancestor rounds. |
| [test_agent_delivery.py](test_agent_delivery.py) | Focused checks for the final workbench execution and delivery boundaries. |
| [test_agent_dialog.py](test_agent_dialog.py) | Answers continue the original task with immutable inputs and existing publication receipts. |
| [test_agent_execution.py](test_agent_execution.py) | Exercise publication, process interruption and durable workbench recovery. |
| [test_agent_extension.py](test_agent_extension.py) | Deterministic regression for unbounded task progress and frozen requests. |
| [test_agent_followups.py](test_agent_followups.py) | Completed runs become immutable parents of fresh, version-checked editing rounds. |
| [test_agent_goal.py](test_agent_goal.py) | Goal decisions use real revisions/compilation and durable model receipts. |
| [test_agent_images.py](test_agent_images.py) | Separate image credentials, scoped placement and no-duplicate image recovery. |
| [test_agent_office.py](test_agent_office.py) | Office export orchestration with real PPTX and explicit local renderer fixtures. |
| [test_agent_quality.py](test_agent_quality.py) | Draft inspection reuses real package checks without publishing a formal audit. |
| [test_agent_skills.py](test_agent_skills.py) | Optional workflow/skill routing preserves the host's real tool and resume behavior. |
| [test_audit_text.py](test_audit_text.py) | 实现：NativeText |
| [test_canvas_editing.py](test_canvas_editing.py) | Manual canvas operations stay editable in the actual exported PPTX. |
| [test_chapter_layout.py](test_chapter_layout.py) | Chapter-local preview/selection: no live model, one logical page at a time. |
| [test_chapter_reference.py](test_chapter_reference.py) | Chapter reference reads through the stdio MCP adapter and broker, without a live server or model. |
| [test_codex_page_contract.py](test_codex_page_contract.py) | 实现：CurrentPageContract |
| [test_codex_ppt.py](test_codex_ppt.py) | Targeted transport/scope tests; real model validation is a separate workbench run. |
| [test_codex_skill_invoke.py](test_codex_skill_invoke.py) | 实现：SchemaAndSkill |
| [test_color_workflow.py](test_color_workflow.py) | Frozen color roles, @22 capability inheritance, and template-free @23 authoring. |
| [test_compact_native_chart.py](test_compact_native_chart.py) | The minimum-height template chart must remain native and keep its full meaning. |
| [test_converted_layout_bounds.py](test_converted_layout_bounds.py) | Isolated single-page SVG and native template checks up to import. No model or live server. |
| [test_deck_contract.py](test_deck_contract.py) | Single-page, in-memory checks for the shared contract; no services or model calls. |
| [test_edit_targets.py](test_edit_targets.py) | Office-import object IDs differ from actual nested PowerPoint shape names. |
| [test_editorial_direction.py](test_editorial_direction.py) | Design-first route selection, editable composition and review semantics. No external calls. |
| [test_editorial_studies.py](test_editorial_studies.py) | Single-page editorial geometry only: no Office, services, image reads or models. |
| [test_frozen_native.py](test_frozen_native.py) | 实现：FrozenNativeTests、ConfiguredWorkflowTests |
| [test_ingest.py](test_ingest.py) | Source linkage, extraction boundaries and failed-import preservation. |
| [test_layout_plan.py](test_layout_plan.py) | Reading intent must refer to the actual source or newly produced page, not decorative boilerplate. |
| [test_layouts.py](test_layouts.py) | Template replacement failures and browser input fidelity. |
| [test_m1.py](test_m1.py) | Concrete contract failures, immutable builds, native data, and connector geometry. |
| [test_method_registry.py](test_method_registry.py) | 实现：MethodRegistry |
| [test_narrative_layout.py](test_narrative_layout.py) | Compound narratives count semantic roles, not outline bullets or fixture/page IDs. |
| [test_native_chart_binding.py](test_native_chart_binding.py) | Business-mode in-place chart binding. Real private source is optional, no model. |
| [test_native_chart_publication.py](test_native_chart_publication.py) | Verify published in-place charts keep original tabular lineage through Office import. |
| [test_native_content_frame.py](test_native_content_frame.py) | Offline, generated suites: select/verify a content frame by what it can actually produce. |
| [test_native_line_style.py](test_native_line_style.py) | Typed line-chart display choices: dense/clear, repeated anchors, hard all, and contrast. |
| [test_native_table_publication.py](test_native_table_publication.py) | Publication lineage for original-template native tables, including a derived total. |
| [test_native_template.py](test_native_template.py) | Original-template filling preserves design parts and never adds masking shapes. |
| [test_native_workspace.py](test_native_workspace.py) | Official native-object export and real template contracts; no model fixtures. |
| [test_office_bridge.py](test_office_bridge.py) | 实现：OfficeBridge |
| [test_orchestration.py](test_orchestration.py) | Targeted work-order tests: no real model, project modification or Office launch. |
| [test_page_resume.py](test_page_resume.py) | Fault injection: page two times out; restarting must reuse page one. |
| [test_pipeline.py](test_pipeline.py) | Local HTTP fixtures exercise provider failures and actual build-stage recovery. |
| [test_planning.py](test_planning.py) | Evidence binding, computation confidence, gaps and executable planning revisions. |
| [test_pptx_import.py](test_pptx_import.py) | Mixed builds exercise ID collisions, pinned conversions, placement and media relations. |
| [test_preview_profile.py](test_preview_profile.py) | 预览色系、占比、低分辨率提示和缓存复用的本地检查。 |
| [test_process_signals.py](test_process_signals.py) | Use an editable connector and a decision shape; no Office process, fixture deck or model. |
| [test_production_agent.py](test_production_agent.py) | Focused regression cases for the new production boundary. No provider, account or cloud access. |
| [test_production_isolation.py](test_production_isolation.py) | One disposable document, no model or cloud access. Exercise actual worker and import paths. |
| [test_prompt_prefix.py](test_prompt_prefix.py) | Message-prefix stability, multimodal placement and frozen request compatibility. |
| [test_resource_library.py](test_resource_library.py) | 本地核对整稿归组、精确原页、可替换权限边界与封存字段同步。 |
| [test_revision.py](test_revision.py) | Object changes, shared data dependencies and atomic validation before publication. |
| [test_routes.py](test_routes.py) | Route selection fails before paid work and preserves frozen template authority. |
| [test_runtime_identity.py](test_runtime_identity.py) | Startup fingerprints detect changed/new/deleted source without exposing settings. |
| [test_scoped_polish.py](test_scoped_polish.py) | Scope and recovery checks use model fixtures, not visual acceptance claims. |
| [test_simple_workbench.py](test_simple_workbench.py) | The public flow generates autonomously and applies one selected-region edit. |
| [test_skill_catalog_trace.py](test_skill_catalog_trace.py) | Deterministic capability catalog and on demand Skill help tests. |
| [test_source_reading.py](test_source_reading.py) | Long-source coverage, reusable readings and canonical production-stage events. |
| [test_stage_delivery.py](test_stage_delivery.py) | Focused checks for content stages, document intake and recoverable native editing. |
| [test_streaming_transport.py](test_streaming_transport.py) | 实现：StreamingTransport |
| [test_studio_context.py](test_studio_context.py) | Focused context and exact source lookup; separate from live model validation. |
| [test_studio_delivery.py](test_studio_delivery.py) | Host delivery receipts and routing: no model-quality claims. |
| [test_svg.py](test_svg.py) | SVG checks generate temporary synthetic inputs; no historical project dependency. |
| [test_template_adaptation.py](test_template_adaptation.py) | Native grafting must preserve artwork, editable data and independent pages. |
| [test_template_index.py](test_template_index.py) | Preview deduplication, incremental imports and resumable visual labels. |
| [test_template_match_integration.py](test_template_match_integration.py) | A one-page template-first workflow integration that makes no model calls. |
| [test_template_overview.py](test_template_overview.py) | 验证原件总览的版本、页序、缺图回退和原始关联保留。 |
| [test_template_packs.py](test_template_packs.py) | Read the actual published PPTX files and exercise the frozen resource boundary. |
| [test_template_review.py](test_template_review.py) | 在隔离单页清单中验证人工配图结论、重建、来源变化和撤销。 |
| [test_template_sources.py](test_template_sources.py) | 核对本机指定 PPTX 的登记、单页提取、来源一致性与缺图处理。 |
| [test_trace_details.py](test_trace_details.py) | Read-only method provenance and operation evidence for the control center. |
| [test_trace_stages.py](test_trace_stages.py) | 实现：Store、StageTrace |
| [test_upstream_studio.py](test_upstream_studio.py) | Native export integration and source preservation; no model-quality claims. |
| [test_visual_studio.py](test_visual_studio.py) | Targeted fault injection, not a claim about model visual quality. |
| [test_workbench_connection.py](test_workbench_connection.py) | Exercise model diagnostics and session status without remote credentials. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
