# AIPPT 可视化工作台技术实现文档

版本1.14.0 · 2026-12-03 · 本地候选。新增结构化页面蓝图、冻结证据与疑点原文回查、按章节精简制作上下文；保留1.10.1交接基线与旧任务恢复。

1.14.0清理强制可见来源标签、固定正文框和固定风格参考，增加单套原版模板的Codex内容适配；实际页图、编辑性及全轮开销见[本轮记录](workflow/template-adaptation-report.md)，实现见[原版适配](app/docs/original-template-adaptation.md)。

后续重心前移到首次生成的质量：真实首稿4/8页需返工，本轮未证明提效。问题、责任和定向修复顺序见[首稿质量计划](workflow/first-draft-quality-plan.md)。

本轮补充可复用的零模型检查入口、原生表格显示合计和嵌套对象编辑寻址。CLI与工作台复用同一检查服务，详见[检查工具](app/docs/presentation-checks.md)及[八页业务演示记录](workflow/business-demo-report.md)。

1.13.0增加阶段审核收据、按需无损分页上下文和旧CLI对象参数编码适配；摘要保留boxPt与引用样式，宿主展开SVG分组箭头属性。实际两套整稿、故障和修复开销见[本轮验证](workflow/codex-context-report.md)。

1.12.1补齐生成记录的Codex蓝图、实际页图、工具服务与模型请求追踪，后续请求按operation绑定，历史未知保留单列；外部模板明确支持驱动。流程与后续任务见[项目审核](workflow/project-audit-20261203.md)。

1.12.0新增Codex CLI驱动，MCP工具直接复用现有PPT服务，主模型由工作台内存连接转发；原有决策循环保留。原请求默认沿用旧驱动，显式driver=codex才进入新实现。详见[驱动与MCP接口](app/docs/codex-driver.md)及[实际业务对照](workflow/codex-ppt-report.md)。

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

源码包为 `dist/aippt-workbench-1.11.1/aippt-workbench-1.11.1.zip`，同目录 `manifest.json`记录ZIP及逐文件SHA256，`package-check.json`记录对应ZIP的解压检查。安装依赖、凭据、用户项目、运行数据库和私有模板原件不打包。上游方法与许可证随包保留。替代前的文档已归档，历史高级 API 只作兼容。

## 13. 验证与明确限制

聚焦检查覆盖Office原稿字节保持、文字及分组内文字修改、原字号/母版/其他ZIP部件保留、重复导入/撤销和独立桌面副本。真实工作台流程与布局记录见experiments/office-workbench-20261201；真实模型只通过当前网页连接使用，测试不读取凭据。

旧手动编辑器的1.0.0验证记录作为历史保存，不代表当前前端仍提供这些控件。源码包核对文件哈希、包内当前文档链接、解压构建和启动；复用本机已安装依赖，不冒称已在全新Windows电脑完成安装。

WPS通过标准PPTX导入导出和默认文件关联支持，具体版本、插件、动画及所有特殊对象不作完整兼容声明。真实PowerPoint修改和导图与WPS本体实测分开记录。未完整实现的动画/TTS/视频等仍在扩展参考中。

## 14. 当前验证与范围

1.11.0的实现与真实工作台对照方法见[结构化设计与原文回查](app/docs/studio-context.md)。新任务记录studioContextVersion=2；旧请求继续使用冻结输入。对照使用同一模型、上传字节、保存大纲、模板与任务目标；模型用量、制作耗时及实际Office页图分别保存，单次合成案例不代表所有题材的视觉质量。

1.10.1交接的既有功能证据包括三页SVG制作、缓存续跑、实际Office导图、来源上下文修正及生成记录交互，见[记录链路摘要](workflow/evidence/current/records-chain-20261202/summary.json)。原版五页保持见[原版核验](workflow/evidence/current/template-fidelity-20261202/summary.json)。这些证据不代表所有题材的视觉质量或用户审美已验收；该SVG案例未验证生图，通用taste站点检查未全通过。

此前同资料真实对照、实际PPTX和页图保留在experiments/upstream-studio-20261201，摘要随源码包提供。验证脚本使用网页已配置模型，不读取凭据。导出集成测试核对原生文字、自由轮廓、分组、稳定页ID、讲稿和过期设计源失效。后续按具体改动定向验证，不默认增加全量测试或独立审批。

上游动画、旁白和视频脚本已随固定版本保留，但尚未接入默认网页业务流程；库中存在不等于全部功能已实测。WPS本体与任意第三方插件未验证；新机器安装检查与本机复用依赖的包检查分开记录。完整旧版说明通过Git标签v1.4.0查看，原发行包保存在本地恢复包。

以下按版本保留实现演进与当时验证范围；当前状态及后续优先级以[技术交接报告](技术交接报告.md)为准。

## 15. 1.6模板库与原生数据工具

WorkflowSpec.templateWorkspace声明结构化制作策略，GoalRequest.templateId可为auto、presentation_core、editorial_bleed。五阶段保持，四个制作相关Skill升级为@2；旧工作流与冻结方法保留。GET /api/template-library返回实际总览图与PPTX下载；/template-library/<id>.png|pptx提供资源。选择存在浏览器项目偏好中，由内容策划生成请求提交，已有文稿保持。

native_workspace.apply_template保留原型Master/Layout固定层和完整槽位身份。模型填原生carrier内容，普通页面可选空白布局自由编排。nativeObjects为制作模型的结构化工具请求，preset调用官方preset_shape_svg，icon解析真实SVG为原生路径分组，chart/table从已登记dataset生成官方原生对象协议。图表支持数据标签、轴标题、主刻度及负值；表格保持源分类名、数值和报告期，数值右对齐。实际导出启用native-charts-and-tables，图表有内嵌可编辑数据工作簿。

data_mapping先让模型选原始单元格范围，再由程序读取数值；单位来自真实列标题，全局报告期要求选中行共享同一列值。不计算公式或暗中聚合重复分类。源定位、单位、合成属性随数据保留，生成的原生图表可重新绑定原数据集。

前页设计上下文保留SVG几何与资源ID，去除文字通道中的图片Base64；实际图片仍保留在设计源和PPTX。实测中暴露的约1.53MB请求因此降至约143KB，原始失败记录保留，封面及图片缓存复用。生图调用使用网页当前独立连接。

模板总览由官方模板预览导出和实际PowerPoint导图生成，抽象示例图片附生成来源。业务验证使用网页真实模型及明确标注的合成演示CSV，不把演示数据当真实经营结果。模板总览与生成PPT分别核对，未接动画或旁白。


## 16. 1.6.1模板浏览更新

模板资源catalog.json新增kind、cover、slides（名称与图片路径）。模板预览图片由同一份PPTX通过Office导图生成；build-template-library.py --refresh-previews仅刷新现有PPTX的图片，不重新编译模板。templates.js隔离模板卡片、原生dialog、逐页导航、总览切换与项目偏好展示，workbench.py开放受限的静态图片路径。内容策划入口继续向既有GoalRequest传递templateId，制作链路与冻结工作流保持presentation@13。

本轮只改善模板浏览与选择，未新增成品主题；真实模型制作验证仍以1.6.0证据为准。本轮在实际浏览器检查30张图片、下载、项目偏好、方向键/Esc/焦点恢复和四个响应尺寸。生成请求只核对templateId后在浏览器中止，没有提交制作任务。后续主题贯穿母版、图表和返修的实现方向见app/docs/template-library-roadmap.md。


## 17. 1.7成套设计模板

当前默认presentation@14，templateThemes=true。四个制作相关方法为@3，资料与大纲仍为ppt-content-plan@1。模板资源位于app/template-packs，上游vendor不改写；template_library.py管理清单扫描、公开索引、资源快照、原型解析及Office主题安装。GoalRequest.templateId使用本地已发布的包ID；旧结构版式ID继续有效。

新建任务时保存模板包清单、SVG原型和总览的冻结副本与哈希。设计模型从图像通道查看整套样稿，以大纲为事实来源；逐页模型只加载所需原型和设计信息。blank原型允许同主题自由构图。当前源项目保存选中的包副本，后续精修复用它，避免同名模板升级改变旧稿。

native_workspace.py为原生图表和表格接收主题，统一系列、表头、文字和网格颜色，并保留源数据绑定。实际PPTX主题色与标题/正文字体也写入Office主题部件，供桌面继续编辑使用。旧工作流未启用templateThemes时保持既有行为。

内置四套各10页内容样稿和11个原型，通过官方原生导出与Office导图生成公开预览。用户后续提供的包可按目录清单接入，无需改Agent工具；原始PPTX/PDF/截图仍需相应整理，当前未声称自动无损重建任意品牌模板。具体文件契约与边界见app/docs/template-packs.md。

1.7真实验证通过网页连接完成四页主题稿与指定页原生精修；实际文件核对Office主题、字体、图表与表格，并确认其他三页源文件与讲稿保持。原始失败记录保留，问题修复后再验证，未用本地模型夹具替代。网页制作用量按页数分配，单页精修行动预算为10，避免在已完成复查后因默认8步不足而需要额外继续。详见experiments/themed-studio-20261201/delivery-summary.json。

## 1.7.1源码与归档整理

历史源码发行包重建为v1.0.0至v1.7.0的Git提交与标签，导入时间不冒充原始开发时间。旧实验、早期技术路线和原发行包经过文件对象校验后纳入本地去重恢复包；不上传材料、请求记录、凭据和用户文稿。当前摘要统一在workflow/evidence/current，完整近期验收文件保留本地experiments。源码克隆首次启动创建干净默认文稿，保留运行中的内存连接与用户项目。打包与解压检查从pyproject.toml读取版本。


## 1.8资料理解、预览索引与精修对照

长段落先按字符位置分段，不再丢失8,000字符以后的结尾。可解析文字超过单次上下文时逐段生成带原文引用的笔记，保存收据与源内容缓存；全部段落读取后再合并。笔记按源内容和模型配置复用，聊天时另取相关原文片段。摘要是压缩表达，不声明保留全部细节；materialReading记录可解析字符覆盖和full/summarized模式。长资料任务按实际规模分配请求和执行时间，达到限制后保留进度继续。

planning方法冻结加载plan-core.md与strategist.md正文及SHA256；上游确认服务器、人工审批与多Agent交接不进入平台流程。阶段事件读取所有stage.*，补齐production/refinement/delivery名称与Skill关联。

外部预览索引与制作包分离，详见app/docs/external-template-index.md。索引使用SQLite和独立缩略图，不保存整套外部PPT。按标准化像素哈希共享标注，视觉标签由当前网页主模型基于实际图片生成。JSONL增量导入和待处理队列支持较大清单；云端处理节点可导出标签与HTTPS预览引用。官方网页授权及用户ppt目录定位已完成，首批真实预览已通过网页模型标注。全库系统标注按用户要求暂缓，不据此声称100GB库已处理或外部模板已适配制作。

精修报告visualRounds记录各轮实际Office图片和哈希，网页按目标页显示修改前后对照。导入外部PPT时优先使用标题对象，再从页面上部选择展示标题，避免把文件绘制顺序中的页脚误作标题；原PPT仍是导出权威。

## 1.8.1夸克真实接入维护

网盘返回的签名FID会变化，按官方FID尾部身份比较父目录和索引资源，API调用仍保留完整FID；避免同目录图片无法配对及刷新重复资源。旧签名索引在重新导入同一引用时迁移，保留已有图片与标签。目录清单与预览同步分别提供可续跑脚本，状态保存在.aippt/quark-client。同步仅处理已配对预览，不读取PPT原件；首批标注任务可在生成记录继续。清单存在独立预览文件夹，当前只按同目录名称匹配；跨目录配对、压缩包内容与原生制作适配留待系统整理阶段。

## 1.9私有模板制作适配与恢复（绿金重构视觉方案已撤回）

模板库扫描内置包及.aippt/template-packs中的本机私有包，包ID不得覆盖内置包，实际预览从包内public目录按允许清单服务。两类包使用相同资源冻结、选型、原型和主题接口；原型中图片编码在文字提示中剔除，实际导出保留真实固定图层。外部索引通过templatePackId关联已发布包，界面将选择带回内容策划。私有原件和素材不随Git或通用发行包分发。

精选绿金模板采用原始图片素材复用和原生页型重建，不宣称原25页无损转换。模板专有标题带归版式层，避免与自由布局共享母版时固定层冲突。缓存恢复工具在独立目录重新绑定已修正模板，保留旧运行收据。精修任务在自身发布当前稿后更新run-source.json，断线时只在当前稿指纹仍匹配时恢复源快照，用户后续修改会使该路径失效。

创建任务结束时核对实际页序是否落实保存大纲，占位稿不得当成完整成稿。对上游自动页码转换丢失前导零的问题，宿主保留SVG明确指定的两位页码为可编辑文字；桌面重排这些页面时需相应更新该文字页码。

## 1.9.1 原版PPTX内容适配

此前绿金SVG重构方案被用户否决，停止发布。私有包mode=native-pptx冻结原始PPTX字节，仅在明确选择时路由到agent/native_template.py。根据实际页图和对象目录选原页面，通过原生shapeId替换已有txBody；保留spPr、图片、渐变、字体及关系部件，修改presentation.xml展示页序，不新增绘图对象。逐页缓存内容请求，Office真实页图驱动一次文字精简和复查；原文件与旧任务仍保留。此路径不调用install_theme，不把图片素材参考误称为原版套用。原版页面容量不足时应精简内容或明确限制，不能叠加纯色板掩盖。

## 1.10.0 阶段证据与记录工作区

agent/trace_stages.py从SQLite事件和步骤收据生成stageTrace；独立保留配置Skill与实际invoke_skill动作。显示冻结正文、阶段状态、起止时刻、结果、产物数量及页定位；最终复查通过可以更新阶段结论，原当轮问题不被抹除。inspection.py额外暴露本任务安全输入摘要与已保存design.json的设计方案，不返回模型密钥或整个原始PPTX资源编码。非Agent资料/大纲任务也有相应阶段视图。progress.py识别原版对象填充的页面缓存。

前端records.js与records.css沿用原应用系统，负责任务筛选、阶段切换、冻结Skill正文、设计方案、真实Office图对比及放大。保留旧renderLegacyTaskTrace作为按需打开的原始诊断，不并排重复堆满所有技术信息。轮询时保留阶段、比较页、步骤展开与键盘焦点，原有继续任务接口复用。

制作策略明确区分原版对象填充与SVG重构。允许重构；原型固定装饰不合适时可用同主题blank，不用厚色块或重复卡片代替构图。默认新项目正文矩形底板移除，既有用户文稿与被冻结任务保持原位。

## 1.10.1 文档与发行交接

1.10.1收尾交接以[技术交接报告](技术交接报告.md)为索引：该维护版沿用1.10.0功能基线，统一开发状态、证据边界、备份恢复和后续优先级。当时对齐文档中的版本号、发行路径及遗留计划表述；历史版本记录和原始验收证据保留，未为纯文档维护重复调用模型。

## 1.11.0 设计与证据上下文

DirectionPage增加blueprint结构，旧visualBlueprint保留摘要和兼容读取。新任务先冻结evidence.json；视觉模型按事实疑点请求sourceQueries，宿主从冻结解析块回取精确原文，携带文件哈希、真实定位和字符偏移，再仅对疑点页做事实复核。未知来源或查询未命中明确保留，返回原文不等于独立事实验收。

studio_context.py选择完整上游章节并记录原文件及传入正文哈希，保持vendor和实际导出契约。逐页上下文保留当前页、整稿主题和简短页序，以前页几何/文字摘要代替完整SVG；返修后仅重传变更页全图，整稿接触表继续保留。context-metrics.json记录实际传入大小；供应商未返回的缓存明细保留未知，不按零命中伪造统计。

基线实测暴露深层局部修改路径触发Windows OOXML打包路径错误。宿主改在工作区短临时目录输出，再复制成品回任务目录，保留原验证和日志；未改写上游vendor。图表设计与复查同时说明当前工具字段范围，避免对未暴露样式进行无效返修。方法和可重复对照入口见[说明](app/docs/studio-context.md)。

### 稳定前缀与原生工具传输

新任务记录promptLayoutVersion=1；主决策、策划与SVG制作将schema/方法、整稿资料、动态页/历史/图片分为三条user消息，前置固定system，稳定JSON键顺序，来源材料不提升权限。旧任务和冻结请求保持原格式；恢复时仍验证完整输入。prompt-metrics.json保存消息长度和哈希，usage.json另存规范化缓存统计，缺失与显式零分别保存。

流式Chat Completions现在按索引组装delta.tool_calls的函数名称和参数，保留用量；原生函数往返与真实流式请求均通过。生产动作仍由宿主执行JSON选择的注册工具，没有把MCP接入等同于缓存。小规模12次真实对照、CLI/MCP排查、用量与耗时边界见[稳定前缀报告](workflow/prefix-cache-report.md)。

## 1.11.1 交付证据与返修路由

新任务studioDeliveryVersion=1：studio_delivery.py在每轮实际导图后比较原/新SVG模块、范围外页面字节及真实构建的备注XML；核对Office报告sourceSha256与当前PPTX、PDF和逐页图哈希。完整收据进入review上下文和polish-report.json，外层工具观察携带收据及已看图页范围。缺失或不一致保留未知，不能据此声称事实独立核验或人工审美通过。

Issue.category区分page、fact、delivery；delivery意见保留且不进入页面返修。记录页区分交付核验与事实问题，完成摘要统一称“待处理问题”，避免将交付核验误称视觉缺陷。旧任务保持原返修方式。供应商缓存统计继续保留跟踪，暂不切换本地Codex驱动，优先解决实际PPT制作问题。
