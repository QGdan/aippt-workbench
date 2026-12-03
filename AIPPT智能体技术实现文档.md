# AIPPT 可视化工作台技术实现

当前版本：1.14.1 · 默认 `presentation@14`。

## 1. 产品与架构

轻量本机Skill和工作流平台。网页分为内容策划、文稿、生成记录和设置；内容策划左侧沟通需求与大纲，右侧参考资料。制作自动执行，用户主要在需求沟通和成稿修改时参与。复杂排版在PowerPoint/WPS自由编辑后同步或导入。

工作台为原生JavaScript/CSS；Python负责模型、资料、大纲、持久化任务与工具。DecisionDriver依据目标选择Skill，agent/tools.py调用实际实现。project.json保存当前对象，SQLite保存任务和步骤收据，ai-runs保存模型输入输出与设计源。凭据仅在服务内存中。

## 2. 上游引入与实际执行

上游[hugohe3/ppt-master](https://github.com/hugohe3/ppt-master)固定提交ecc52633e52b010b42cc74264500d5b8aadf170b，完整Skill目录放在app/vendor/ppt-master，包括参考、模板、图形、制作脚本及其许可。vendor-lock.json记录提交和下载包SHA256。旧方法快照保留在agent-skills/upstream/ppt-master，供旧任务恢复。

agent/upstream_studio.py是当前制作适配器。它直接调用官方svg_quality_checker.py、svg_to_pptx.py，将设计SVG转换为可编辑的原生DrawingML。Quick Generate模式省去人工确认文件，不绕过导出器实际要求的SVG契约。模板样稿通过官方template_preview_pptx.py生成，包含两套共30页及其真实母版和版式。当前工作流将所选原型的固定层、母版、版式与槽位作为实际输出契约。两套30种16:9版式提供总览与下载；任意外部品牌PPTX自动套版仍需专门适配。

## 3. 五阶段方法

默认presentation@14，productionProfile=ppt-master；早期工作流保留原方法恢复，不原地替换。

| 阶段 | 核心Skill | 产物 |
| --- | --- | --- |
| planning | ppt-content-plan@1 | 资料定位、叙事和对话大纲 |
| design | ppt-art-director@3 | 整稿视觉计划、逐页构图与素材需求 |
| production | ppt-upstream-author@3 | 逐页设计SVG、原生PPTX和对象映射 |
| refinement | ppt-deck-editor@3 | 全稿视觉诊断、针对性重设计与复查 |
| delivery | ppt-deliver@3 | PPTX/PDF、实际页图及桌面往返 |

五个核心方法并不要求固定顺序逐项执行。新任务按用途选择executor-base、native-shape-authoring、当前visual-style等参考的完整章节，图片和数据分支按需加入，并记录来源及传入正文哈希；旧任务继续使用冻结请求。驱动器不反复携带所有专业文件；制作上下文与模型请求独立保存。个人Codex Skill与平台运行时方法分开管理。

## 4. 资料接入

支持 PDF、DOCX、PPTX、TXT/MD、CSV/XLSX、PNG/JPEG/WebP，可多文件上传。来源 ID 与说明可自动生成。保留原文件、哈希、解析块、原始段落或物理页位置。DOCX 从正文 XML 提取文字/表格，PPTX 使用 python-pptx 提取逐页文字/表格，纯文本支持 UTF-8 与 GB18030。

资料文本是证据，不作为 Agent 指令。文档嵌入图片、批注、母版和复杂版式不保证完整提取；需要的图片可单独上传。扫描 PDF/图片没有可读文本时不伪造识别结果，保留解析限制。数据集保持类别/系列等长；CSV/XLSX 不自动计算公式。

## 5. 内容大纲与聊天

DraftContent 包含标题、Brief、叙事、逐页 slideId/title/objective/bullets/visualSuggestion/notes/sourceIds 和限制。大纲不等于已渲染文稿。GET /api/outline 返回当前版本、来源变更提示和方法名称。

outline-create 把相关阶段方法、资料块定位、主题与页数交给主模型；outline-chat 带当前完整大纲、最近对话和用户要求，要求保留未改变页的 ID，输出完整新大纲及简短说明。手动改动通过 outline-save 保存。全部使用同一工作台内存模型连接。

大纲存为 outlines/000N/outline.json，current.json 指向当前版本；保存时校验 outlineRevision，避免覆盖另一窗口的修改。模型步骤使用固定请求和结果收据，保存步骤只对不可变版本文件记哈希。网页脏数据先保存再聊天/制作。

## 6. 共享整稿设计与逐页制作

生成请求携带outlineRevision，冻结所选大纲；直接Agent制作没有大纲时，使用同一内容规划模块自动起草并保存版本。StudioDirection包含自由配色、字体角色、跨页motif，以及逐页visualBlueprint、信息关系、上游模板路径和imagePrompt。设计不局限于三套配色或13个旧预设，用户明确颜色偏好仍进入设计要求。

新任务的逐页模型读取整稿主题与当前页结构化蓝图、简短页序、当前页完整内容和冻结材料、实际模板SVG、前页几何/文字摘要，以及选用的上游参考章节。输出完整1280×720 SVG，按选定模板契约组织页面，或选择空白布局自由组织整张画布；文字、路径、渐变、原生形状和独立图片参与构图，不再锁定正文y=174..488pt。重要事实、原标题、来源和限定保留，讲稿沿用大纲。已有图片通过真实asset ID解析并内嵌；生图需求调用工作台独立生图连接，不让模型虚构本地路径。

每页执行XML与外部资源检查、官方SVG契约检查；格式问题把实际错误反馈模型修正，不影响已成功页。官方整稿转换生成原生PPTX，office_bridge.import_pptx以稳定slideId/title/notes建立可映射对象，复杂对象仍保存在不可变PPTX。PptxGenJS和旧规划器保留给历史工作流及已有对象编辑。

## 7. 全稿看图重设计与恢复

实际PowerPoint导出PNG/PDF后，模型同时接收全稿缩略图和本次目标页图，结合原始大纲和设计计划检查构图、信息关系、字体层级、素材与跨页节奏。针对问题页可重新设计SVG，再经官方原生导出、重新导图和复查。最多两次返修机会，最后明确保留剩余问题，不输出虚构美观评分，不把结构通过等同于设计优秀。

reviewSlides只限制本次诊断与重设计页，其他页复用已有SVG。upstream-authoring/current.json记录设计源及对应projectToken；用户手动、桌面或其他操作修改项目后，旧源失效，改用当前对象的改稿路径，防止覆盖新内容。此类稿件的复杂重设计可更新大纲后重新制作，当前不从任意编辑后的PPTX完整反推原始SVG。

每页、设计、转换、发布、导图和诊断均有持久化步骤，完整模型响应与输入冻结；失败继续未完成步骤。输出SVG、上游日志、原生文件、contact-sheet、逐轮诊断及polish-report保存在ai-runs/<任务>/upstream-studio。原有Office不可用时的浏览器实际页图回退仍明确标注renderer，不能冒充PowerPoint。

## 8. 撤销重做与项目发布

删除/AI修改/Office导入共用 project.json 与 commit_project 写入。项目提交同时保存历史索引和哈希命名快照，位于 .pptflow/editor-history.json、editor-snapshots/。撤销/重做恢复完整文稿，deck.revision 继续递增以避免旧版本路径冲突；撤销后新编辑清空重做分支。历史随项目保存在本机，刷新页面后仍可用。

发布采用同一个提交意图写入项目、历史和元数据；已有步骤收据可复用，避免恢复任务时重复提交。文件哈希、版本和范围检查用于防止丢稿，不引入人工审批。历史是项目修改级，不是逐次按键级；预览/PDF 不作为对象历史内容。

## 9. AI 局部改稿

用户框选后发送 ai-revise、applyDirectly=true。请求包含当前页、目标对象、区域、主题、相关 Skill 和允许补丁。模型生成范围内修改，保存后刷新预览，无二次应用按钮。其他页及范围外对象不得改动。平台原生生成稿的空白区域仍可让AI增加文字、形状或已有图片；Office导入稿仅修改现有映射对象。手动删除使用manual=true，AI不得冒用。

用户手动改过的内容不会因旧版本结果而被覆盖。大纲和成稿是分别保存的阶段产物；成稿局部改字不会自动反向重写大纲，再次按大纲生成会以所选大纲重新制作。

## 10. 模型与请求

主模型与生图模型独立配置和测试，凭据只存服务内存。兼容第三方服务的 JSON 模式仍明确在 system 中要求输出 JSON，这是此前第三方接口问题的修复点。请求/响应和使用量保存在任务目录，Authorization 不写入产物。

实际业务检查通过工作台 API 使用其当前连接，不读取凭据文件，不替换本地模型夹具。凭据导入是单独维护行为，不属于测试脚本。HTTP 408/429及全部5xx（包括524）可继续；流中断也可显式继续未完成步骤。完整响应优先复用；不完整片段单独缓存，不当作完整JSON发布，不在未知状态下自动连发。网页不要求用户配置高级预算/续接/审批参数。

## 11. 主要 API

| 方法与路径 | 内容 |
| --- | --- |
| GET /api/state | 文稿、主题、模型、execution（阶段/页缓存/流进度）、editorHistory、workflowRef |
| POST /api/upload | 原始文件体，X-Filename / X-Source-ID / X-Source-Origin |
| GET /api/outline | 当前内容大纲及状态 |
| POST /api/outline-create | brief、instruction、pageCount、outlineRevision |
| POST /api/outline-chat | outlineRevision、message |
| POST /api/outline-save | outlineRevision、outline |
| POST /api/agent | goal、mode、automatic、workflowRef、outlineRevision、designStyle、reviewSlides |
| POST /api/patch | baseRevision、manual、operations |
| POST /api/editor-undo、editor-redo | 项目级撤销/重做 |
| POST /api/office-import | 修改后的PPTX文件体及X-Filename |
| POST /api/office-open | buildId、application=default/powerpoint/wps，打开独立副本 |
| POST /api/office-sync | buildId，读取桌面已保存副本并按office-import导入 |
| GET /api/agent/workflows | 阶段Skill只读展示 |
| GET /api/agent/skills/<ref> | Skill完整正文、输入输出、来源与工具 |
| POST /api/ai-revise | slideId、region、instruction、applyDirectly |
| POST /api/build、render | 当前版本编译、Office/PDF 导出 |
| POST /api/model、image-model | 模型配置 |
| GET /api/agent/runs、/<id>/trace | 任务状态与实际方法/工具记录 |
| GET /artifacts/<buildId>/... | 已生成文件下载 |

项目独立路由为 /p/<id>/api/...。修改请求携带 X-Pptflow: workbench、X-Project-Token；X-Request-ID 可使重复提交返回同一任务。大纲等接口契约已导出到 app/schemas。

## 12. 运行目录与交付

Python 3.12+、Node、PowerShell 7、微软雅黑、Edge；实际 PDF/页图需要 PowerPoint。新电脑运行 setup-aippt.ps1，之后 start-aippt.ps1。默认端口 8080；默认演示项目 examples/workbench，用户项目 aippt-projects，运行库 .aippt。不要将密钥或用户项目混入源码包。

源码包为 `dist/aippt-workbench-1.14.1/aippt-workbench-1.14.1.zip`，同目录 `manifest.json`记录ZIP及逐文件SHA256，`package-check.json`记录对应ZIP的解压检查。安装依赖、凭据、用户项目、运行数据库和私有模板原件不打包。上游方法与许可证随包保留。替代前的文档可查Git历史，历史高级 API 只作兼容。

## 13. 验证与明确限制

聚焦检查覆盖Office原稿字节保持、文字及分组内文字修改、原字号/母版/其他ZIP部件保留、重复导入/撤销和独立桌面副本。当前工作台验证摘要见 workflow/evidence/current/template-adaptation-20261203；旧完整记录已清理；真实模型只通过当前网页连接使用，测试不读取凭据。

旧手动编辑器的1.0.0已提交验证记录可查Git历史，不代表当前前端仍提供这些控件。源码包核对文件哈希、包内当前文档链接、解压构建和启动；复用本机已安装依赖，不冒称已在全新Windows电脑完成安装。

WPS通过标准PPTX导入导出和默认文件关联支持，具体版本、插件、动画及所有特殊对象不作完整兼容声明。真实PowerPoint修改和导图与WPS本体实测分开记录。未完整实现的动画/TTS/视频等仍在扩展参考中。


## Codex 驱动与后端调度

Codex 驱动由 agent/codex_driver.py 启动本机 CLI，模型请求经工作台内存连接转发，MCP 工具复用现有制作服务，不另写 PPT 引擎。详情见 [Codex/MCP](app/docs/codex-driver.md)、[生成记录](app/docs/generation-records.md)。

```mermaid
flowchart LR
    U[网页任务与大纲] --> R[冻结任务与Skill修订]
    R --> D{驱动}
    D --> C[Codex CLI + 模型转发]
    D --> S[原有Agent决策循环]
    C --> M[PPT MCP工具]
    S --> T[共享PPT工具内核]
    M --> T
    T --> P[蓝图 / 数据 / 原文回查 / 原生制作]
    P --> O[Office导图 / 确定性检查]
    O --> V[实际页图定向判断与必要修复]
    V --> F[PPTX / PDF / 桌面往返]
    R -.事件与步骤.-> E[SQLite / 阶段工具服务轨迹]
    T -.执行收据.-> E
    O -.产物与哈希.-> E
```

记录页区分配置的方法与实际调用，按 operation 关联请求和工具，未知归属单列；新任务继续积累记录。历史测试任务在本轮清理后不再作为在线演示入口。

## 模板、上下文与质量工具

内置四套设计包与两套结构版式；本机私有包不随源码发行。外部预览索引只负责检索，需发布适配包才能制作。当前蓝金原版支持 Codex 声明内容区替换，绿金仅支持原驱动填字，详见 [原版适配](app/docs/original-template-adaptation.md)、[模板包](app/docs/template-packs.md)、[外部索引](app/docs/external-template-index.md)。全库标注暂缓。

结构化蓝图、冻结证据原文回查和精简上下文见 [实现说明](app/docs/studio-context.md)。供应商未返回的缓存统计保持未知，稳定前缀与原生工具传输已接入，缓存效果专项暂缓；不能把 MCP 接入直接当作缓存已解决。

结构、图表/工作簿、编辑对象和 Office 证据由 [可复用检查工具](app/docs/presentation-checks.md) 执行；模型负责实际视觉、叙事与关系判断。业务限定保留在正文，来源审计信息放备注，不强制来源小字、固定风格或统一正文边框。后续优先修设计和生成，见 [首稿质量计划](workflow/first-draft-quality-plan.md)。

## 维护与交付

SVG 转换器已从旧研究目录迁到 `app/vendor/svg2pptx`，示例/本机配置与测试路径同步。依赖版本、许可证见 [第三方记录](app/THIRD_PARTY_NOTICES.md)。历史研究与测试包删除，当前版本和目录说明由 `workflow/check-project-consistency.py` 检查。

当前验证和明确限制以 [交接报告](技术交接报告.md) 为准；开发分工与每次修改后的版本一致性要求见 [AGENTS](AGENTS.md)。
