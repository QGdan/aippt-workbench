# AIPPT 可视化工作台技术实现文档

版本 1.4.0 · 2026-12-01 · 当前交付版

## 1. 产品与操作流程

平台是 Skill 和工作流驱动的轻量本机应用。内容策划、文稿、生成记录和设置分别成区；资料与大纲合并，左侧沟通内容、右侧管理参考资料；从主题或上传资料起稿，在大纲区与 AI 讨论或直接修改，再制作原生 PPT。制作阶段自动调用工具，不要求用户协助 Agent 执行。生成后可直接编辑对象或框选区域让 AI 修改。

大纲讨论是用户主动改善内容的功能，不是每阶段都必须经过的审批。制作使用当前工作流声明的设计与看图精修闭环；配图和额外检查依据内容选择，不增加人工审批。旧高级协作方案和过期状态见 archive/。

## 2. 技术组成与边界

| 层 | 实现 | 责任 |
| --- | --- | --- |
| 工作台 | 原生 JavaScript/CSS，web/views.js、outline.js、desktop.js、app.js | 路由分区、内容编辑、画布、设置、下载 |
| 驱动器 | agent/drivers.py、goal.py | 依据目标和实际观察选择 Skill/工具 |
| 方法层 | SkillSpec、WorkflowSpec、stage_methods.py | 按职责选择方法，可替换和独立版本化 |
| 工具层 | agent/tools.py | 明确参数和产物的注册工具 |
| 内容阶段 | planning/draft.py、draft_models.py | 大纲生成、聊天、保存和版本 |
| 文稿制作 | planning、layouts、revision、PptxGenJS | 原生对象及项目规格、编译 |
| Python 基础能力 | native.py，python-pptx | 独立创建/打开、增页、文本/图形/图片/表格、检查与保存 |
| 模型适配 | providers/text.py、providers/images.py | 主模型、生图独立连接；兼容 Chat Completions/Responses |
| 存储 | project.json、SQLite、版本目录 | 当前文稿、阶段输入、步骤收据与实际产物 |

网页只提交业务操作及 workflowRef，不把 PPT-master 目录或工具实现写进 UI。独立 Skill 方法包可通过运行配置的 skillRegistry 挂载；DecisionDriver 可替换，基础工具不依赖特定方法包。个人 Codex Skill 与平台运行时 Skill 是不同层。

## 3. PPT-master 的拆分与使用

上游为 [hugohe3/ppt-master](https://github.com/hugohe3/ppt-master)，固定提交 `ecc52633e52b010b42cc74264500d5b8aadf170b`，MIT。入口、workflows 和 references 共 142 份 Markdown 与许可证保存在 app/agent-skills/upstream/ppt-master；source-manifest.json 保存路径和 SHA256。平台没有复制上游的阶段审批要求。

当前默认工作流 `presentation@11`（v7/v8与@1方法快照仍保留历史任务兼容）：

| 阶段 | 接入的小 Skill | 使用方式 |
| --- | --- | --- |
| intake | material-intake、material-understand | 资料解析记录方法，理解资料时注入内容阶段 |
| outline | brief-to-story、outline-plan | 主模型读取相关方法、资料定位和 Brief，返回完整逐页大纲 |
| outline-refine | outline-dialog、outline-finalize | 讨论、增删重排、手动保存，保留当前大纲版本 |
| design | visual-system、page-layout | 模型产出实际配色、字体角色、逐页任务、关系与构图方向 |
| draft | native-author、data-express、speaker-notes | 按当前大纲制作可编辑页面、数据与讲稿 |
| polish | polish@2 | 根据真实页图诊断并应用当前页补丁 |
| review | visual-review@2 | 重新渲染返修页，核对改善并记录剩余问题 |
| visual | image-plan | 需要时通过独立生图工具生成单张图片 |
| refine | local-refine | 单页或框选改稿，保留非目标对象 |
| check | quality-draft | 依据具体问题选择结构/容量/实际页图检查 |
| deliver | publish-export | 构建当前 PPTX/网页预览，需要时导出 PDF |

| office | office-handoff | PowerPoint/WPS桌面编辑、修改稿导入与继续AI精修 |

原有16个名称有 `ppt-` 前缀和 `@3` 版本；新增 `ppt-polish@2`、`ppt-visual-review@2`。模板工作区、参考页重建、动画旁白三个扩展 Skill 标为 reference-only，未进入默认执行。它们的说明不是已实现的工具能力。

Skill 文件包括 YAML 元数据、可独立使用的阶段执行方法、输入输出、实际工具列表与上游出处；skill.json 用于运行时契约，provenance.json 记录来源。每阶段读取相关方法；制作任务冻结生产阶段方法包，避免夹带整套资料/大纲流程。模型可跳过、返回或只调用必要方法。通用上游 SVG 制作、复杂模板/动画脚本并未整体移植。

## 4. 资料接入

支持 PDF、DOCX、PPTX、TXT/MD、CSV/XLSX、PNG/JPEG/WebP，可多文件上传。来源 ID 与说明可自动生成。保留原文件、哈希、解析块、原始段落或物理页位置。DOCX 从正文 XML 提取文字/表格，PPTX 使用 python-pptx 提取逐页文字/表格，纯文本支持 UTF-8 与 GB18030。

资料文本是证据，不作为 Agent 指令。文档嵌入图片、批注、母版和复杂版式不保证完整提取；需要的图片可单独上传。扫描 PDF/图片没有可读文本时不伪造识别结果，保留解析限制。数据集保持类别/系列等长；CSV/XLSX 不自动计算公式。

## 5. 内容大纲与聊天

DraftContent 包含标题、Brief、叙事、逐页 slideId/title/objective/bullets/visualSuggestion/notes/sourceIds 和限制。大纲不等于已渲染文稿。GET /api/outline 返回当前版本、来源变更提示和方法名称。

outline-create 把相关阶段方法、资料块定位、主题与页数交给主模型；outline-chat 带当前完整大纲、最近对话和用户要求，要求保留未改变页的 ID，输出完整新大纲及简短说明。手动改动通过 outline-save 保存。全部使用同一工作台内存模型连接。

大纲存为 outlines/000N/outline.json，current.json 指向当前版本；保存时校验 outlineRevision，避免覆盖另一窗口的修改。模型步骤使用固定请求和结果收据，保存步骤只对不可变版本文件记哈希。网页脏数据先保存再聊天/制作。

## 6. 按当前大纲制作

生成请求携带 outlineRevision、automatic=true 和配置的 workflowRef。服务读取并冻结当前大纲，Agent 的 context 包含 contentOutline。create_deck 把逐页内容及相关视觉/原生方法交给制作模型；页数不同会返回明确问题，不发布错误页数。输出按保存的大纲规范 ID、顺序、标题和已有讲稿。

布局使用平台实际支持的槽位和资源。无图片时可用 text-cover、text-content 或原生三步 flow-content，不虚构 SVG 资源。框架保留图表/表格/图片能力，模型根据内容选择。编译成功后生成网页预览，进入编辑区。不会自动宣称自然语言事实已核实。

## 7. 网页改稿与桌面编辑

网页移除拖动、字体/字号、插入、对齐、表格数据等复杂手动编辑入口，相关旧前端已归档。保留对象/区域选择、删除、撤销重做和AI改稿。大纲仍可直接编辑，属于内容规划。

浏览器/PowerPoint-WPS切换位于预览下方。浏览器提供快速内容预览，PowerPoint模式在需要时生成真实页图，并显示桌面操作：应用选择、打开编辑副本、下载PPTX、同步保存、导入修改稿和刷新实景。

桌面打开在项目desktop-edit/<buildId>/中创建独立副本，不允许用户修改冻结构建文件。系统默认应用通过文件关联打开；显式PowerPoint/WPS查找注册的App Paths。未安装或未注册时，用户可下载文件自行打开。同步读取这一副本，上传导入适用于另存文件或其他设备。

## 7.1 Office原稿与AI往返

Office导入独立于“作为资料上传PPTX”。office-import把原文件保存为不可变输入，解析可识别文字、表格、图表、图片及分组内文字，建立原生shape ID路径和内容快照。officeSource记录源文件、快照及哈希；新导入产生新快照，支持撤销。

未修改时导出直接复用原PPTX字节。修改时以原文件为底稿，python-pptx只编辑映射对象，再把受影响的slide XML/图表数据部件写回原ZIP；其他原生部件原样保留。不会用模板重新拼装整份文稿，也不把未知对象变成截图。解析不了的对象保留在原文件中，无法在网页选中。

导入稿AI支持现有文字、位置、文字样式和删除；新增对象、图片替换、页面结构调整等继续在桌面完成再导入。复杂混合富文本的替换可能归并为首段/首运行样式。浏览器对主题背景、复杂形状和分组只作近似内容预览；原文件和实际Office页图才是排版依据。网页不会宣称任意PPTX都能完整编辑。

## 7.2 设置中的阶段方法

设置新增阶段Skill页，读取/api/agent/workflows并选择当前workflowRef，按阶段展示方法名称、版本、用途与实际工具。展开只读，不调用模型或运行工具。阶段无固定审批顺序；未启用的扩展参考不冒充当前执行方法。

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

源码包 dist/aippt-workbench-1.4.0/aippt-workbench-1.4.0.zip 与 manifest.json 对应，附文件 SHA256；安装依赖、凭据和用户数据库不打包。上游方法与许可证随包保留。替代前的文档已归档，历史高级 API 只作兼容。

## 13. 验证与明确限制

聚焦检查覆盖Office原稿字节保持、文字及分组内文字修改、原字号/母版/其他ZIP部件保留、重复导入/撤销和独立桌面副本。真实工作台流程与布局记录见experiments/office-workbench-20261201；真实模型只通过当前网页连接使用，测试不读取凭据。

旧手动编辑器的1.0.0验证记录作为历史保存，不代表当前前端仍提供这些控件。源码包核对文件哈希、包内当前文档链接、解压构建和启动；复用本机已安装依赖，不冒称已在全新Windows电脑完成安装。

WPS通过标准PPTX导入导出和默认文件关联支持，具体版本、插件、动画及所有特殊对象不作完整兼容声明。真实PowerPoint修改和导图与WPS本体实测分开记录。未完整实现的动画/TTS/视频等仍在扩展参考中。

## 14. 1.3.0生成恢复与方法升级

主模型采用SSE增量接收，按大纲逐页精简上下文并缓存。1.2.0曾提供16个@2阶段方法与presentation@9，当前已升级至第15节的视觉制作策略；设置可展开完整方法与来源。顶部进度和任务详情读取持久化收据与流片段，不以模拟百分比代替实际进展。HTTP524、超时和断流可继续未完成步骤，缓存的完整页面复用。实现、目录、边界和故障归因见[生成恢复说明](app/docs/generation-recovery.md)。

## 15. 1.3.0视觉质量与自动返修

详见[PPT-master深度剖析与改造](app/docs/ppt-master-analysis.md)。当前工作流通过productionProfile=visual-studio声明制作策略，界面不硬编码阶段或Skill内容。

- design_library.py提供三套角色色、字体组合和13种预设原生构图；复杂关系可用freeform自由原生编排，生成该页专用的可编辑布局。预设不是强制内容容器。
- planning/design.py调用网页主模型形成DesignDirection，保存pageJob、relationship、visualFocus、layoutId及实际theme/layouts。planning/pages.py逐页制作，冻结请求与产物；自由编排也进入同一缓存、编译和编辑链。
- agent/polish.py实际渲染、逐页看图、生成局部补丁、应用并重新渲染复查。最多两轮针对性返修，随后报告未解决问题，不加人工审批、不伪造审美分数。完整诊断、补丁和图片哈希可追溯。
- 新制作及AI精修整稿通过create_deck/build_preview进入闭环；区域修改保持轻量。PowerPoint不可用时可用浏览器实际页图诊断，报告明确区别渲染来源。
- 风格库API为GET /api/design-library，样页资源为/design-library/<style>.png或.pptx。GoalRequest.designStyle选择auto/cobalt/clay/forest。任务trace的polish包含实际精修报告，execution显示polish/repair/review。
- 旧v7—v9与@1/@2方法不原地覆盖；1.2.0源包及文档保存在archive/workbench-1.2.0-20261201。当前源码包仅附空白演示项目和公开样例，不复制用户上传目录。

## 16. 1.4.0按目标与选页精修

默认presentation@11，精修与复查方法升级为@2；v10及原方法保留恢复。网页“精修本页”提交mode=improve、reviewSlides=[当前slideId]；省略reviewSlides仍检查整稿。范围只适用于improve，拒绝空值、重复ID与不存在页面。预算按本次页数估算。驱动器在调用修改、生成图片和单页审核工具前核对范围；看图循环只诊断指定页及其返修页。编译仍生成完整PPTX以供继续编辑，精修不会重新生成其他页面。

用户本次goal注入视觉诊断，并冻结与当前标题匹配的大纲页作为语义参照；生成过程使用本次大纲快照。检查主张与来源的层级、关键数字的视觉角色以及并列、因果、条件等关系，避免只检查溢出。补丁保持标题、数据、讲稿和非目标页，setText仅能用于footer且必须等于确定性compactFooter结果。报告保存reviewSlides、deckPages、实际reviewedPages、renderer和剩余问题；完成结果的selectedSlideId让网页回到目标页。

新构图库声明footnotePolicy=compact：等价的草稿/初稿/待核对状态只出现一次，保留来源、数据口径与具体限定；无对应核验状态时保留草稿身份。footer采用两行32px槽位。旧布局默认preserve，其历史输入与渲染不隐式迁移。完整主张和讲稿不因页脚整理被截短。

验证脚本workflow/check-scoped-polish-live.cjs通过网页API使用已连接模型，创建三页独立对照，再从浏览器选择第三页精修；workflow/collect-scoped-polish.py比较前两页PPTX XML和全部讲稿，收集PowerPoint实际页图。摘要在experiments/scoped-polish-20261201/delivery-summary.json。旧1.3源码包及文档在archive/workbench-1.3.0-20261201。
