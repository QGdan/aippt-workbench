# 工作流、维护工具与当前证据

产品版本统一读取 `app/pyproject.toml`；默认工作流 `presentation@85`，Skill 修订独立。根目录 `AGENTS.md` 规定每次修改后核对版本与路径。开发由 gpt-6.1-sol 审核优化，gpt-6.1-terra 执行，由宿主实际选模。

[PPT 资源库维护](resource-library.md)说明三库的构建、已封存检索字段增量同步和 8080 核对。[整稿去重](library_reexports.py)按原序对照已登记的总览页。[夸克归档](archive-library-duplicates.py)按正式库移出落选副本及其总览。[Dot 整理](compact-dot-exports.py)维护可还原的分批导出和独立工位文件。

当前使用 [1.22.66 验收记录](audit-resolution-1.22.md#acceptance-1-22-66)、[项目评估](current-project-assessment.md)与[模板库双范式方案](template-library-design.md)。历史实验仅按其冻结方法回读。

[流程图选型与排版实验](flowchart-design-research.md)对比 AI 手写路径与结构化布线。[按需方法与工具追踪](skill-decomposition-plan.md)记录子 Agent 的能力边界和验证结果。[长任务执行工作流](agent-development-workflow.md)维护 @85 工作单、验证和接续边界。[原始架构提案](agent-orchestration-proposal.md)记录 @77 的诊断和设计取舍。

[设计质量系统](designer-quality-system.md)维护跨场景美术指导、选版策略、评审口径与可验证边界。

[照片全景与局部验证](first-draft-quality-plan.md#photo-workflow)说明授权双页输入。默认仍用单页、零模型预览。

[AIPPT项目后续提升PPT质量的研究文档](AIPPT项目后续提升PPT质量的研究文档.md)对照水墨课堂与青岚预算首稿，定位选图、排版和编辑问题，给出按场景采用的设计标准、实施优先级、评估口径与检查清单。结论以文内研究基线为限，不是新版本验收。

[专业设计研究与 Skill 重构提案](presentation-design-research.md)汇总专业依据、案例、开源实现、当前能力缺口及迁移设计，供后续开发参考。运行版本及交付状态仍以现行验收记录为准。

本次全库发布完成、去重追加归档、8080 数量核验和本机清理记录见[收尾审计](post-run-audit-20261220.md)。

`catalog-quark-templates.py` 和 `organize-quark-templates.py` 依次建立本地原件快照及预览关联，`quark-catalog.html` 为离线目录的页面模板。使用方式见[本地整理入口](template-library-design.md#本地整理入口)。

`prepare-native-preview.py` 按已登记制作包或指定原件提取单页对象，按需导出单页 PNG。详见[模板库方案](template-library-design.md)。

## 模板长图预览

[导出脚本](export-template-overviews.py)逐份读取原件。[PowerPoint 导图脚本](render-preview-pages.ps1)每份只打开一次，按原始顺序渲染全部页面，包含隐藏页。内页按列等宽排列。[离线查看器](overview-viewer.html)按 `manifest.json` 的页面坐标放大裁片。只用本机 PowerPoint 和 Pillow，不要求安装 iSlide。默认输出离线文件。增加 `--register` 后可将已核验的完整总览登记为 8080 主预览，不覆盖商品图、原件或历史配对。

```powershell
# 只预览范围，不取文件、不启动 Office
python -B -X utf8 workflow/export-template-overviews.py --pack blue-gold-sail
python -B -X utf8 workflow/export-template-overviews.py --quark missing
# 已验证的单份样张。--run 才实际处理，已有完整输出会复用
python -B -X utf8 workflow/export-template-overviews.py --pack blue-gold-sail --register --run
# 列出当前范围内尚未发布的原件，不下载
python -B -X utf8 workflow/export-template-overviews.py --quark pending
```

`--local` 可指定本机 .ppt 或 .pptx 文件、递归目录。`--quark` 读取现有本机快照，所有网盘模式共用下方四项筛选条件，范围为 `pending`（尚未发布到网盘）、`missing`（缺图）、`review`（待复核）、`unpaired`（尚无正式配图）或 `all`。可用 `--code` 限定图库编号。夸克实际取件需要已授权的官方工具和 `--session-input`。批处理使用下方发布入口。一次仅处理获准的范围，私有引用不写入导出清单。

默认原始渲染宽度为 2048 像素，封面通栏，后续 3 列，可用 `--columns 2` 或 `--columns 4` 调整。默认只保存总览、坐标清单和浏览页，长图超过尺寸范围时分段。`--page 9` 仅导出第 9 页，`--all-pages` 额外保留全部高清页，二选一。已登记模板包在已发布 PPTX 哈希一致时可复用本机单页图，移走这些图会回退到裁片。输出位于 `.aippt/quark-client/exported-previews/<来源编号>/<版本与参数摘要>/`，可指定 `--output`。打开 `index.html` 查看，分享 JPG 时无需浏览页。

运行时只清理 `tmp/ppt-overview-cache/` 下带本工具标识的独立工作目录，保留本地原件和正式结果。异常退出后再次执行会检查并清除遗留的工作目录。已有 PowerPoint 窗口时主动停止，失败记录在导出根目录的 `failures.jsonl`。本机原件按文件内容和设置跳过已完成项，云端按快照版本与设置判断，远端有变化时先刷新快照。不会自动重试失败项。

`--register` 要求默认输出位置、完整页序及可追溯来源。`--pack` 需先建立该包的原生页关联；`--quark` 需保留本次快照版本和原件编号。不能把未知来源的 `--local` 图片、单独一页或其他版本的总览直接登记。工作台只读取当前快照中完整且哈希匹配的结果，原始配图仍保留。此开关只负责本地登记。

## 全库总览发布

[发布脚本](publish-quark-previews.py)和[单独导图脚本](export-template-overviews.py)共用第 4 版夸克筛选条件。只暂缓原件超过 50,000,000 字节，以及原始文件名、来源目录或明确标签中标注“快闪”“轮播”“动态”的模板。恰好 50 MB 可以处理。脚本不按自动生成的分类或建议名推断动态属性。“动画”“动效”“转场”等字样、自动播放、页内对象动画、交互和媒体均不触发排除。PPTX 和旧式 PPT 均直接交给 PowerPoint 只读导出，不再检查动画结构和时间轴。已发布项保持不变，旧的动态检查结果不影响复用。

优先处理职场与汇报、教学答辩及竞赛路演，按真实目录标识分批。两路下载预取，前后两批共用有限的临时空间。每批复用一个 PowerPoint 实例，两路拼图；上传后每张图片仍逐一回读并校验 SHA-256，最多两路并行回读；网盘写入由单独线程依次执行。每批在 `timings.json` 记录原件下载、PowerPoint 导图、拼图、本地登记、上传、回读、旧图移动、新图移动、目录确认和图库同步耗时。待机时遇到已有 PowerPoint 会话会等待退出，不干预用户文稿。上传、移动和未知结果不自动重发。临时网络或服务异常仅对只读请求延迟复查，下载已有部分内容时停止。

```powershell
# 离线统计当前候选、暂缓和异常数量，也可用 --code 指定单份或重复指定
python -B -X utf8 workflow/publish-quark-previews.py --all
# 已授权的执行或续办，$request 为本次用户原始请求文本。不要并发启动第二份
python -B -X utf8 workflow/publish-quark-previews.py --all --batch-size 5 --run --session-input $request
# 只读查看当前任务
Get-Content -Encoding UTF8 .aippt/quark-client/preview-publications/progress.json
```

- 使用已授权的官方工具和本机 PowerPoint。下载到独立临时目录，只读打开，禁用宏。PPTX 常规打开失败时使用只读修复视图，原始页面标识和顺序必须一致。失败保留原件及原配图，列入进度文件。不会自动调用模型。
- 以 PPT 文件名生成同目录 JPG，超长文稿另有 `_总览_002.jpg` 等续图。原图为 PNG 或在其他目录时，仍按 PPT 名生成 JPG。未匹配和多候选文稿可独立补图。目录冲突时不覆盖未知文件。
- 每批新图先上传至 `ppt/总览替换待清理_20261216/新图中转` 的独立目录，回读 SHA-256 后仅将明确配对的旧图移到同级 `旧图` 下。按原件目录移入新图，核对最终标识、大小和原件时间后提交本地数据库。官方 CLI 1.0.26 没有删除网盘文件的命令。运行中不要删除中转目录或将它纳入新一轮原件扫描。
- 在 `.aippt/quark-client/preview-publications/` 下新建空文件 `pause` 会在安全边界暂停。确认进度已停止后移除该空文件，重跑同一命令可续办。已发布项跳过，已导出且校验通过的成品复用。发生写入结果不明时先只读核对原目录和中转目录，禁止直接重提。清理临时文件时保留项目的导图成品、真实问题和官方操作记录。

### 如何读进度

`progress.json` 中 `filterRevision` 为 4，`planned` 为启动时的候选数，`completed` 为本次已发布数，`totalPublished` 包含此前发布的文稿。`excludedLarge` 先计超限文稿，`excludedByLabel` 对其余文稿按快闪、轮播、动态依次计数，同一份只计一次。`priorFailed` 和 `failed` 分别记录此前原件格式异常数和本次失败清单。候选剩余数为 `planned - completed - len(failed)`，包含正在处理的批次。`publishing` 是正在切换的编号。

已建立 `preview-publications/archive/dedup-v1.json`。其中 698 组 PPT 通过已导出的源文件 SHA-256 确认为重复，共 716 份重复资源已从图库和后续队列排除，并将 PPT 与对应总览图移动到 `ppt/模板重复归档_20261219/`，不做永久删除。原始路径字段仍作为来源追溯，当前路径字段表示实际保留或归档位置。尚未取得源哈希的同名同大小文件只列为候选，不自动按名称删除。

旧的动态判定保存在 `preview-publications/archive/`，仅供追溯和优先安排旧候选，不再拦截发布。`source-errors.json` 只记录打不开的原件版本。原件读取异常与模板类型筛选分开统计。

[8080 图库](http://127.0.0.1:8080/#settings/quark) 的“待同步网盘”保留所有未发布项，包括本轮暂缓的模板。当前只执行脚本筛出的候选。历史 50 MiB 接口限制和客户端取件记录只用于追溯。

## 维护入口

- [项目评估与开发顺序](current-project-assessment.md#后续执行顺序)维护下一步和验收依据。[模板库设计](template-library-design.md)维护数据关系、候选分组及原件处理方法。[首稿计划](first-draft-quality-plan.md)维护制作质量原则和历史问题。
- 初次安装和日常启动见[根说明](../README.md#启动工作台)。当前正式入口为 [8080](http://127.0.0.1:8080/)。

```powershell
# 仅在新增、删除或移动自维护文件后先同步目录索引
python -B -X utf8 workflow/check-project-consistency.py --sync-readmes
# 核对文档、版本、路径与工作流
python -B -X utf8 workflow/check-project-consistency.py
# 主服务运行时，读取版本、源码、工作流、模板与历史记录
python -B -X utf8 workflow/check-main-workbench.py
```

索引脚本保留手写说明，维护范围为 `app/` 与 `workflow/` 内自维护目录。旧镜像与第三方锁定源码不递归更新。只有准备发行时才按[源码发行说明](../交付说明.md#源码发行)打包和验包。

退役模板的 `build-template-packs.py` 与 `editorial_narrative.py` 随原资源移入镜像归档，不再是本目录维护入口；位置与边界见[归档说明](../archive/README.md)。归档内文档和脚本保持独立维护。

## 文件维护与恢复

| 类型 | 处理方式 |
|---|---|
| 运行日志和缓存 | 先确认没有任务占用，只清理界定范围内的旧日志、缩小图、空测试目录与未跟踪的 Python 字节码。不可将依赖、模板和源目录一并清空 |
| 实验副本 | 先核对对应正式项目的相对路径、字节数与内容哈希，再检查复现入口。旧问题台账、失败记录、唯一来源、Office 页图及回执保留 |
| 运行数据 | `.aippt/`、`aippt-projects/`、`examples/`、`materials/` 和 `organize-??????/` 分别承担运行、来源或撤回职责。迁移见[私有资料与恢复](../交付说明.md#私有资料与恢复) |
| 已发布和历史版本 | 保留已发行 ZIP、验包收据、冻结方法与兼容镜像。用 Git 查询源码历史，无需再次复制压缩包 |

2026-12-16 清理了过期诊断、临时验证文件、未跟踪字节码和已核实的重复任务副本。历史问题与原始回放证据仍保留。旧版 `cleanup-summary.json` 是 2026-12-04 的历史收据，不能用来报告本次结果。

## 单页最小验证

研发验证默认最多一页，先本地检查，未经明确授权不自动整稿压测或批量返修。合成输入仍在 [fixtures](fixtures/README.md)，从中只取当前一页及其必要来源。

```powershell
# 默认只预览范围，不创建任务、不调用模型
python -B -X utf8 workflow/check-codex-ppt-live.py --slide P03 --template auto
```

上例预览数据页。图文输入用 `python -B -X utf8 workflow/check-codex-ppt-live.py --fixture earth-photo --slide P01 --directory experiments/earth-style5-20261213`。本机已有该任务，加 `--readback` 仅从工作台回读并更新实验摘要。新建须选择独立目录并获授权。首次发布后不修改或重发。 预览和回读均显示原任务的产品、风格及上下文修订。首稿回读另核对实际 PPTX 哈希。

[流程图诊断](process_geometry.py)在机制图单页验证与 `--readback` 中生成 `create-process-geometry.json`；也可单独传入构建目录和 `--slide` 页 ID 检查。命令行与 @82 机制图候选、发布质检共用检测实现。未绑定或相交线索需结合实际图与读者任务判断，不触发重新发布。见 [P05 证据](agent-development-workflow.md#process-81)。

预览优先读取 8080，离线时读取 `development-workflow.json`；授权执行时读取正式 8080 的 `/api/state.workflowRef`，`--workflow` 仅用于显式覆盖。默认 `--template auto` 按大纲匹配原版，未匹配页独立构图。只有用户当前任务授权真实单页调用时才加 `--run`。用户未设置人工预算时不施加请求数、行动轮数或累计活跃时间上限；保留取消、真实错误和未知结果防重复发送。

确定性检查复用 `python -m pptflow check --project <单页项目>`；需要实际编辑保存时复用 `render --edit-probe` 和已有Office适配器。旧八页专用收集、编辑性和浏览器压测脚本已删除，不重新维护一套测试链。

统一以8080主工作台验收。先运行 `python -B -X utf8 workflow/check-main-workbench.py`，只读核对运行进程、启动源码指纹、版本、路线、Skill正文/工具、模板预览与规则，以及各项目返回的历史任务和步骤读取。脚本拒绝把其他端口当主工作台验收，不发起模型或制作任务。

历史 1.21.3 / presentation@22 的 8080 源码、注册与历史读取核对已通过（PID 58080，637 源文件，指纹一致），工具派发由本地测试覆盖，见[1.21.3 验收](audit-resolution-1.21.md#follow-up-1-21-3)。[2026-12-04 验收记录](evidence/current/main-workbench-acceptance-20261204/README.md)保留为历史；上述结果不能替代真实模型制作质量验收。

控制中心只读核对已有任务，例如 `node workflow/check-records-browser.cjs http://127.0.0.1:8080/p/<已有制作项目ID> <输出目录>`。脚本拦截非 GET 和外部请求，检查当前执行画布、冻结方法、精确输入输出、台账与视口；选中的任务须有可读取输入输出的操作；未记录的资料、大纲、Skill 或检查关系标记缺项，不创建模型任务。8081 等仅是临时预览，不代替主工作台验收。

## 模板选页试验

[单页选版工具](try-template-reuse.py) 使用本机私有绿金完整原件和[页级声明](../app/template-packs/green-gold-photo.json)，不依赖网盘或模型。原件版本及哈希须与声明一致。使用方式和候选依据见[项目评估](current-project-assessment.md)。

```powershell
python -B -X utf8 workflow/try-template-reuse.py
python -B -X utf8 workflow/try-template-reuse.py --exclude-page 7
# 仅需导出一页时指定一个尚未创建的目录
python -B -X utf8 workflow/try-template-reuse.py --output experiments/green-gold-sample
```

不带 `--output` 只比较候选。导出生成 `deck.pptx` 和 `selection.json`。本机已核对的样张在 `experiments/native-reuse-20261214/adjusted/`。该脚本保留独立试验入口。正式选版由 `POST /api/template-match` 调用应用内匹配模块。

## 当前路线

新任务默认优先复用已适配原版，同套内逐页选择。没有合适原页时使用独立 SVG，也可手动选择整稿自由构图。图库可按需缓存单图。未启动批量模型标注、整稿压测或整页图片转换。

1.22.66 默认 `presentation@85`。观众版排除提示、警告和出处，相关内容写入讲稿。历史修订随旧任务读取。

```powershell
# 明确一页及本页原生对象；不调用模型。--render 复用 Office 导图和独立编辑探针。
python -B -X utf8 workflow/check-native-template-fidelity.py --local-page 7 --text "12=原生内容适配" --source <原版PPTX> --output experiments/<本次单页>/result.json --render
python -B -X utf8 workflow/check-main-workbench.py
node workflow/check-records-browser.cjs http://127.0.0.1:8080/p/<已有制作项目ID> tmp/main-workbench-ui
```

两份拟实施文档：[路线一：原生模板填充](../路线一_原生模板填充技术实现文档.md)、[路线二：整页图像生成与可编辑化](../路线二_整页图像生成与可编辑化技术实现文档.md)。包含代码复用、调度、接口、编辑性与单页验证，不代表已接入或已通过真实模型验证。

<!-- directory-inventory -->

## 目录、版本与调用

现行维护脚本、业务样例和当前问题台账。退役模板样本脚本随资源归档，不作为当前命令；真实模型验证通过运行中工作台 API 调用内存连接。

产品版本统一读取 [pyproject.toml](../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [evidence/](evidence/README.md) | 子目录职责、文件与调用说明见入口。 |
| [fixtures/](fixtures/README.md) | 子目录职责、文件与调用说明见入口。 |
| [template-profiles/](template-profiles/README.md) | 子目录职责、文件与调用说明见入口。 |
| [agent-development-workflow.md](agent-development-workflow.md) | AIPPT 长任务开发工作流 · 执行台账 |
| [agent-orchestration-proposal.md](agent-orchestration-proposal.md) | AIPPT 长任务架构提案：主 Agent 编排与质检，专业 Agent 隔离执行 |
| [AIPPT项目后续提升PPT质量的研究文档.md](AIPPT项目后续提升PPT质量的研究文档.md) | AIPPT项目后续提升PPT质量的研究文档 |
| [archive-library-duplicates.py](archive-library-duplicates.py) | 按正式库已确认的重复关系，归档夸克副本及其总览。默认只读本地计划，不操作同文件历史归档。 |
| [archive-quark-duplicates.py](archive-quark-duplicates.py) | Archive exact duplicate Quark PPTs and their published overview images. |
| [audit-resolution-1.21.md](audit-resolution-1.21.md) | 1.21.0 审计修复与验收对照 |
| [audit-resolution-1.22.md](audit-resolution-1.22.md) | 1.22 原版选页与模板图库验收 |
| [build-design-library.py](build-design-library.py) | Publish honest previews from the same editable recipes used by production. |
| [build-native-template-adaptation-queue.py](build-native-template-adaptation-queue.py) | 生成夸克原件的初始取件清单。工作台再按正式库的旧编号、用途、格式与发布状态筛选。 |
| [build-resource-library.py](build-resource-library.py) | 本机三库的唯一构建入口。默认只读；--run 校验总览并发布，--sync-visual 只增量同步封存记录。 |
| [build-template-library.py](build-template-library.py) | Export official template workspaces and make overviews from actual Office pages. |
| [catalog-quark-templates.py](catalog-quark-templates.py) | 从夸克官方检索或目录清单建立本机原件目录，保留无预览的 PPT 和 PPTX。 |
| [check-codex-ppt-live.py](check-codex-ppt-live.py) | Preview one-page validation; --run explicitly uses the workbench memory connection. |
| [check-desktop-save.ps1](check-desktop-save.ps1) | PowerShell 启动或系统集成脚本。 |
| [check-main-workbench.py](check-main-workbench.py) | Read-only acceptance of current source on the main 8080 workbench; no model tasks. |
| [check-native-template-fidelity.py](check-native-template-fidelity.py) | Prove actual generated PPTX retained original design parts, independently of model opinions. |
| [check-project-consistency.py](check-project-consistency.py) | Check versions and active app/workflow guides; --sync-readmes excludes archive content. |
| [check-records-browser.cjs](check-records-browser.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [check-release-package.py](check-release-package.py) | Isolated package check only; does not replace acceptance on the main 8080 workbench. |
| [check-svg-marker-normalization.cjs](check-svg-marker-normalization.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [check-template-library-browser.cjs](check-template-library-browser.cjs) | Node 工具或编译实现，由宿主脚本调用。 |
| [cleanup-summary.json](cleanup-summary.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [compact-dot-exports.py](compact-dot-exports.py) | 整理 Dot 已完成快照。默认检查可复原的重复导出，--duplicates 只归档落选稿的独立工位文件。 |
| [current-project-assessment.md](current-project-assessment.md) | 当前项目评估与后续计划 |
| [deduplicate-quark-templates.py](deduplicate-quark-templates.py) | 基于已验证 PPTX 源哈希建立夸克模板去重表并隐藏重复记录。 |
| [designer-quality-system.md](designer-quality-system.md) | AIPPT 设计质量系统：如何让首稿经得起专业评审 |
| [development-workflow.json](development-workflow.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [export-template-overviews.py](export-template-overviews.py) | 逐份导出演示文稿预览。默认只列计划，--run 后以大封面和等宽内页生成长图。 |
| [first-draft-quality-plan.md](first-draft-quality-plan.md) | 首稿质量与制作路线 |
| [flowchart-design-research.md](flowchart-design-research.md) | AIPPT 流程图选型：业务关系先行，坐标由工具计算 |
| [inspect-quark-template-on-demand.py](inspect-quark-template-on-demand.py) | 按需读取单个夸克 PPTX，生成原生对象适配档案；不会批量取件，也不保留 PPTX。 |
| [install-template-fonts.ps1](install-template-fonts.ps1) | PowerShell 启动或系统集成脚本。 |
| [inventory-native-template-packs.py](inventory-native-template-packs.py) | Create a private native-object and font inventory for current native template packs. |
| [inventory-quark-templates.py](inventory-quark-templates.py) | Resume a read-only directory inventory using the separately installed official CLI. |
| [library_assets.py](library_assets.py) | 按夸克原目录和文件用途识别组件集。原页内容另由已经封存的检索字段提供。 |
| [library_database.py](library_database.py) | 从夸克快照发布去重后的正式库。重复来源只保留编号映射和选择依据。 |
| [library_dedup.py](library_dedup.py) | 按逐页画面相同或整稿相似度至少 99% 归组。只合并直接匹配胜出稿的副本。 |
| [library_reexports.py](library_reexports.py) | 按同页数、同顺序的完整页图核对近重复。复用已发布总览，不留切图。 |
| [library_visual.py](library_visual.py) | 核验夸克原件的导出记录与每段总览。仅保存整张原页的像素摘要。 |
| [native-template-adaptation.md](native-template-adaptation.md) | 夸克原版模板原生适配 |
| [organize-quark-templates.py](organize-quark-templates.py) | 按网盘真实目录关联预览与文稿，生成本机标签、建议名、可检索目录及可选的整理草案。 |
| [overview-viewer.html](overview-viewer.html) | 页面入口与结构。 |
| [package-aippt.py](package-aippt.py) | Package the local source release without user projects, credentials or installed dependencies. |
| [post-run-audit-20261220.md](post-run-audit-20261220.md) | 夸克模板全库发布收尾审计 |
| [prepare-native-preview.py](prepare-native-preview.py) | 登记已关联制作包或指定图库编号的本机原件，提取内置图和所选页对象。--render 额外用 PowerPoint 导出该页。 |
| [prepare-template-index.py](prepare-template-index.py) | Prepare a streaming template/preview manifest on a workstation or cloud processing node. |
| [presentation-design-research.md](presentation-design-research.md) | PPT 专业设计体系研究与 Skill 重构提案 |
| [process-template-index.py](process-template-index.py) | Import a streamed manifest or label pending previews through the workbench's configured model. |
| [process_geometry.py](process_geometry.py) | 核对实际 PPTX 流程图的箭头落点、原生连接绑定及 Office 文字与路径的相交线索。 |
| [publish-original-template.py](publish-original-template.py) | Publish an already rendered private original PPTX, without rebuilding its design. |
| [publish-quark-previews.py](publish-quark-previews.py) | 批量发布模板总览，仅按 50 MB 上限及快闪、轮播、动态标记筛选。默认只读本机。 |
| [quark-catalog.html](quark-catalog.html) | 页面入口与结构。 |
| [quark-client.py](quark-client.py) | Run the separately installed official CLI; never read its account/token configuration. |
| [render-preview-pages.ps1](render-preview-pages.ps1) | PowerShell 启动或系统集成脚本。 |
| [resource-library.md](resource-library.md) | PPT 资源库的构建、检索与复核 |
| [skill-decomposition-plan.md](skill-decomposition-plan.md) | AIPPT 子 Agent 能力目录与开发计划 |
| [sync-quark-previews.py](sync-quark-previews.py) | Retrieve a bounded batch of paired preview images through the official CLI. |
| [template-adaptation-report.md](template-adaptation-report.md) | 原版模板适配与设计约束审核 |
| [template-fonts.md](template-fonts.md) | 模板字体准备 |
| [template-library-design.md](template-library-design.md) | 模板库双范式与选版方案 |
| [try-template-reuse.py](try-template-reuse.py) | 在本地原版副本上比较图文页，按需填充一页原生文字和照片。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
