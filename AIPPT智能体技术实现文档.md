# AIPPT 可视化工作台技术实现文档

版本 1.0.0 · 2026-12-01 · 当前交付版

## 1. 产品与操作流程

平台是 Skill 和工作流驱动的轻量本机应用。资料、大纲、编辑、生成记录和设置分别成区；从主题或上传资料起稿，在大纲区与 AI 讨论或直接修改，再制作原生 PPT。制作阶段自动调用工具，不要求用户协助 Agent 执行。生成后可直接编辑对象或框选区域让 AI 修改。

大纲讨论是用户主动改善内容的功能，不是每阶段都必须经过的审批。设计、配图、检查和导出依据需要调用，不要求走完固定清单。旧高级协作方案和过期状态见 archive/。

## 2. 技术组成与边界

| 层 | 实现 | 责任 |
| --- | --- | --- |
| 工作台 | 原生 JavaScript/CSS，web/views.js、outline.js、editor.js、app.js | 路由分区、内容编辑、画布、设置、下载 |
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

当前默认工作流 `presentation@7`：

| 阶段 | 接入的小 Skill | 使用方式 |
| --- | --- | --- |
| intake | material-intake、material-understand | 资料解析记录方法，理解资料时注入内容阶段 |
| outline | brief-to-story、outline-plan | 主模型读取相关方法、资料定位和 Brief，返回完整逐页大纲 |
| outline-refine | outline-dialog、outline-finalize | 讨论、增删重排、手动保存，保留当前大纲版本 |
| design | visual-system、page-layout | 原生制作时提供视觉与表达方法 |
| draft | native-author、data-express、speaker-notes | 按当前大纲制作可编辑页面、数据与讲稿 |
| visual | image-plan | 需要时通过独立生图工具生成单张图片 |
| refine | local-refine | 单页或框选改稿，保留非目标对象 |
| check | quality-draft | 依据具体问题选择结构/容量/实际页图检查 |
| deliver | publish-export | 构建当前 PPTX/网页预览，需要时导出 PDF |

以上名称均有 `ppt-` 前缀和 `@1` 版本。模板工作区、参考页重建、动画旁白三个扩展 Skill 标为 reference-only，未进入默认执行。它们的说明不是已实现的工具能力。

Skill 文件包括 YAML 元数据、精简方法、输入输出、实际工具列表与上游出处；skill.json 用于运行时契约，provenance.json 记录来源。每阶段读取相关方法；制作任务冻结生产阶段方法包，避免夹带整套资料/大纲流程。模型可跳过、返回或只调用必要方法。通用上游 SVG 制作、复杂模板/动画脚本并未整体移植。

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

## 7. 画布编辑

| 能力 | 行为 |
| --- | --- |
| 基础对象 | 点击、拖动、四角缩放、双击文字；Enter 保存、Shift+Enter 换行、Escape 取消 |
| 文字 | 字体/字号/颜色/粗斜体/下划线/文字对齐，单对象样式避免污染共享主题 |
| 多选 | Shift 增减对象、空白区域框选；批量样式、复制、删除、成组移动 |
| 排版 | 左中右、上中下对齐；三个以上对象横/纵分布；单个对象相对画布对齐 |
| 插入与层级 | 文字、形状、图片、原生表格/图表；复制、删除、置顶/置底 |
| 数据 | 表格逐单元格编辑和增删末行列；图表类别/系列/数字编辑 |
| 页面 | 新增、复制、删除、上下移动，保留至少一页，支持清空对象为空白页 |
| 快捷键 | Ctrl+Z、Ctrl+Y / Ctrl+Shift+Z、Ctrl+A、Ctrl+D、Delete、方向键，Shift 方向键 10pt |

对象属性与 AI 改稿分成侧栏标签，避免全部表单同时展开。图表同一 dataRef 的关联实例同步更新，界面明确提示。示例图表的 synthetic 标记保留。表格/图表输出为原生 PowerPoint 对象和嵌入数据，不是截图。

## 8. 撤销重做与项目发布

编辑/页面修改共用 project.json 与 commit_project 写入。项目提交同时保存历史索引和哈希命名快照，位于 .pptflow/editor-history.json、editor-snapshots/。撤销/重做恢复完整文稿，deck.revision 继续递增以避免旧版本路径冲突；撤销后新编辑清空重做分支。历史随项目保存在本机，刷新页面后仍可用。

发布采用同一个提交意图写入项目、历史和元数据；已有步骤收据可复用，避免恢复任务时重复提交。文件哈希、版本和范围检查用于防止丢稿，不引入人工审批。历史是项目修改级，不是逐次按键级；预览/PDF 不作为对象历史内容。

## 9. AI 局部改稿

用户框选后发送 ai-revise、applyDirectly=true。请求包含当前页、目标对象、区域、主题、相关 Skill 和允许补丁。模型生成范围内修改，保存后刷新预览，无二次应用按钮。其他页及范围外对象不得改动。空白区域可增加文字、形状或已有图片。人工编辑使用 manual=true，允许模板之外的自由调整；AI 不得冒用此标记。

用户手动改过的内容不会因旧版本结果而被覆盖。大纲和成稿是分别保存的阶段产物；成稿局部改字不会自动反向重写大纲，再次按大纲生成会以所选大纲重新制作。

## 10. 模型与请求

主模型与生图模型独立配置和测试，凭据只存服务内存。兼容第三方服务的 JSON 模式仍明确在 system 中要求输出 JSON，这是此前第三方接口问题的修复点。请求/响应和使用量保存在任务目录，Authorization 不写入产物。

实际业务检查通过工作台 API 使用其当前连接，不读取凭据文件，不替换本地模型夹具。凭据导入是单独维护行为，不属于测试脚本。网络未知状态不盲目重发，明确 HTTP 失败保留可恢复结果。网页不要求用户配置高级预算/续接/审批参数。

## 11. 主要 API

| 方法与路径 | 内容 |
| --- | --- |
| GET /api/state | 文稿、主题、数据集、模型状态、editorHistory、workflowRef |
| POST /api/upload | 原始文件体，X-Filename / X-Source-ID / X-Source-Origin |
| GET /api/outline | 当前内容大纲及状态 |
| POST /api/outline-create | brief、instruction、pageCount、outlineRevision |
| POST /api/outline-chat | outlineRevision、message |
| POST /api/outline-save | outlineRevision、outline |
| POST /api/agent | goal、mode、automatic、workflowRef、outlineRevision |
| POST /api/patch | baseRevision、manual、operations |
| POST /api/editor-undo、editor-redo | 项目级撤销/重做 |
| POST /api/slide-edit | action=add/duplicate/delete/move、slideId、index |
| POST /api/ai-revise | slideId、region、instruction、applyDirectly |
| POST /api/build、render | 当前版本编译、Office/PDF 导出 |
| POST /api/model、image-model | 模型配置 |
| GET /api/agent/runs、/<id>/trace | 任务状态与实际方法/工具记录 |
| GET /artifacts/<buildId>/... | 已生成文件下载 |

项目独立路由为 /p/<id>/api/...。修改请求携带 X-Pptflow: workbench、X-Project-Token；X-Request-ID 可使重复提交返回同一任务。大纲等接口契约已导出到 app/schemas。

## 12. 运行目录与交付

Python 3.12+、Node、PowerShell 7、微软雅黑、Edge；实际 PDF/页图需要 PowerPoint。新电脑运行 setup-aippt.ps1，之后 start-aippt.ps1。默认端口 8080；默认演示项目 examples/workbench，用户项目 aippt-projects，运行库 .aippt。不要将密钥或用户项目混入源码包。

源码包 dist/aippt-workbench-1.0.0/aippt-workbench-1.0.0.zip 与 manifest.json 对应，附文件 SHA256；安装依赖、凭据和用户数据库不打包。上游方法与许可证随包保留。替代前的文档已归档，历史高级 API 只作兼容。

## 13. 验证与明确限制

真实主模型 gpt-6.1-sol 经运行工作台验证资料读取、大纲生成、聊天调整、手动保存、当前大纲成稿。生成页数、顺序和标题与保存大纲一致。真实浏览器验证对象拖动/缩放/格式/图片、表格/图表数据、页面管理和撤销重做，以及多选排版；移动端各分区无横向溢出。证据与脚本见交付说明。

聚焦测试覆盖新阶段、来源定位、历史分支、原生数据和连续样式修改；夹具测试与真实模型记录分开。无法用一次简单业务验证保证所有材料/主题都生成同样质量。

当前不提供完整 WPS/Office：复杂富文本、任意分组/组合变换、母版、全部特效、任意外部 PPTX 的无损编辑导入、完整动画/TTS/视频仍未实现。上传 PPTX 当前用于材料提取；截图/照片内部元素也不会自动变成独立对象。上游所有脚本的完整兼容不属于已交付声明。
