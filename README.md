# AIPPT 智能体工作台

当前版本：1.22.66（未打包） · 默认工作流 `presentation@85` · [当前验收](workflow/audit-resolution-1.22.md#acceptance-1-22-66)

**文稿边界：** 网页从大纲生成首稿时新建独立项目。选中的局部模板和关联来源随稿复制，候选、原件检查和数据映射不写共享库。精修沿用当前文稿。

**部署状态：** 主入口 8080 的实际运行身份见[本版验收](workflow/audit-resolution-1.22.md#acceptance-1-22-66)。服务重启后需在设置中恢复仅保存在会话内的模型连接。

在本机网页整理资料和逐页大纲，制作可编辑 PPT，查看 PowerPoint 实际页图，也可导入桌面修改稿。新任务默认由本地 Codex 驱动，原生 Agent 驱动已[冻结](frozen/native-agent-1.16.0/README.md)。

[设计质量系统与验证边界](workflow/designer-quality-system.md) · [照片全景与局部操作](app/docs/workbench.md#标记照片主体) · [首稿质量开发工作流](workflow/first-draft-quality-plan.md#photo-workflow) · [研究报告](workflow/AIPPT项目后续提升PPT质量的研究文档.md)。新建指定原版任务按读者目标核对选图、蓝图与实图。下方三稿是历史样例，不是新修订的模型验收。

## 新建首稿的执行方式

[主管分派与分章制作](workflow/agent-development-workflow.md)使用一个父任务、独立的执行会话和一次宿主发布。主管不直接写页。章节 Agent 通过[能力目录](workflow/skill-decomposition-plan.md)按需读取方法，实际调用可在运行控制中核对。多章先做有代表性的正文，后续章共享设计合同、按需查看通过筛选的 PowerPoint 试排图，正式页序不变。自由正文可在章节内用真实照片或主张试排，选用后保留可编辑对象。运行控制中的“Agent 工作单”显示角色、页范围、方法、权限和结果。原有任务、定向编辑、非首稿调用不强制迁移。

## 启动工作台

```powershell
.\setup-aippt.ps1  # 首次安装
.\start-aippt.ps1
```

打开 [工作台](http://127.0.0.1:8080/)。需要 Python 3.12+、Node、PowerShell 7、Edge、中文字体；实际页图/PDF 需要 PowerPoint。密钥仅存服务内存，重启后在设置恢复连接。

## 从这里开始

| 需要做什么 | 入口与范围 |
|---|---|
| 按内容找模板 | 打开[模板库](http://127.0.0.1:8080/#settings/resources/templates)，按场景、风格和颜色筛选。旧编号自动找到保留稿。可下载[去重明细](http://127.0.0.1:8080/api/resource-library/duplicates.csv)核对选留依据与同封面差异页 |
| 换页或找素材 | [页替换库](http://127.0.0.1:8080/#settings/resources/pages)区分参考页与已声明槽位。[素材库](http://127.0.0.1:8080/#settings/resources/assets)展示筛选后的专用组件页和模板标记页，AI 按需检索已有标记。见[维护与统计口径](workflow/resource-library.md) |
| 核对 AI 的选版 | 在[内容策划](http://127.0.0.1:8080/#outline)选择自动模板和设计优先。制作后打开同项目的[运行控制](http://127.0.0.1:8080/#tasks)，在“资源追踪”查看检索词、原件和逐页出处 |
| 查看原件重导图 | 在[图库](http://127.0.0.1:8080/#settings/quark)筛选“原件重导总览”，点击内页放大。选择“网盘已替换”或“待同步网盘”查看发布进度 |
| 按来源查原件 | [夸克模板图库](http://127.0.0.1:8080/#settings/quark) 支持原名、编号、标签、配色与明暗筛选。点击“获取预览图”只读取所选图片 |
| 判断能否制作 | 筛选“可用于制作”，查看已关联并适配的原版包。“原生页与对象”可核对原件导图和声明槽位 |
| 核对剩余资源 | 筛选“待复核配图”，选择本地原件与图片并排比较，确认、排除、暂缓或撤销。详情见[模板库设计](workflow/template-library-design.md#未归档与图片核对) |
| 制作演示文稿 | 在[内容策划](http://127.0.0.1:8080/#outline)打开已保存的大纲。默认设计优先，按主证据和内容关系选版，可在制作前逐页换版，未匹配页可独立使用 SVG |
| 安排下一轮开发 | [现状与路线图](workflow/current-project-assessment.md#后续执行顺序)从真实候选样本核对开始，明确工作顺序、依赖和完成依据 |

## 当前交付与边界

GitHub 仓库提供工作台源码、标注工具、冻结方法和[验收摘要](workflow/audit-resolution-1.22.md#acceptance-1-22-56)。下文的 `output/` 链接指向制作电脑上的课堂样稿与逐页报告。用户项目、夸克原件、索引数据库、标注回执和模型连接均保留在本机。

正式索引现有 3,842 套模板和 140 份专用素材稿，见[三库说明](workflow/resource-library.md)。全库发布前，本机 6,501 份文稿中，4,654 份有配图关联，4,077 份已与配图成对归档。图库关联 2 个可制作原版包。另有绿金独立第 7 页只换字，当时共有 3 个预置原版包。绿金完整原件支持第 4、7、12 页换字和指定照片替换，蓝金扬帆保留 8 个适配页。详见[工作台操作](app/docs/workbench.md)和[原版能力](app/docs/template-packs.md#三个可用原版包)。

早期定向样稿只用于诊断，不属于当前交付。见[角色与交接](workflow/agent-development-workflow.md)。

## 项目导航

| 入口 | 内容 |
| --- | --- |
| [app](app/README.md) | 产品源码、运行配置、模板与功能说明 |
| [workflow](workflow/README.md) | 维护工具、可复用业务输入、当前问题台账与后续计划 |
| [当前项目评估与发展计划](workflow/current-project-assessment.md) | 2026-12-16 本机清点、能力边界和分阶段计划 |
| [技术交接](技术交接报告.md) | 当前状态、运行资料与已知边界 |
| [技术实现](AIPPT智能体技术实现文档.md) | 调度流程、API、数据与工具关系 |
| [审计输入（历史）](AIPPT后续技术实施与验收指南.md) | 1.19.1 时的审计建议，字段不代表当前 API；现行实现以技术实现文档为准 |
| [执行画布与证据链](app/docs/generation-records.md#执行链与证据边界) | 输入到交付的连接、可证明关系及尚未实现范围 |
| [候选与验收状态](workflow/development-workflow.json) | [当前验收](workflow/audit-resolution-1.22.md#acceptance-1-22-7)与制作前换版范围 |
| [配色来源与首稿决策](app/docs/presentation-color-guidance.md) | 设计来源、色彩角色与实际页面应用 |
| [路线一：原生模板填充](路线一_原生模板填充技术实现文档.md) | 原生填充技术设计，已实现范围见当前验收 |
| [路线二：整页图像与可编辑化](路线二_整页图像生成与可编辑化技术实现文档.md) | 整页生图、图片稿、Codia 转换及编辑性核对的拟实施方案 |
| [交付说明](交付说明.md) | 启动、发行包与验收范围 |
| [AGENTS](AGENTS.md) | 开发分工、目录维护与版本一致性要求 |
| [archive](archive/README.md) | 退役 SVG 资源镜像及 Git 恢复入口；不参与现行正文索引维护 |
| [dist](dist/README.md) | 当前源码发行说明；当前版本未打包 |

本机 `.aippt/` 保存私有模板、索引和设置；`aippt-projects/` 保存用户项目；`experiments/` 保留必要的单页验证与复现证据；`examples/` 是默认启动文稿；`materials/` 是清理时保全的原始上传资料。`organize-??????/` 保存官方清单、整理与撤回记录，随私有数据库保留。迁移前看[私有资料与恢复](交付说明.md#私有资料与恢复)。现行 `app/`、`workflow/` 目录由 README 说明职责与版本；`archive/` 保留历史入口，不递归生成或更新正文索引。

整页生图和图像转换路线暂缓。研发验证默认单页、零模型预览，不自动重试。见[路线计划](workflow/first-draft-quality-plan.md)。

## 维护与历史记录

正式验收使用 8080。`python -B -X utf8 workflow/check-main-workbench.py` 只读核对运行身份、源码、路线、Skill、模板和历史记录。文档与版本检查使用 `python -B -X utf8 workflow/check-project-consistency.py`。开发分工及维护要求见 [AGENTS.md](AGENTS.md)。

[1.19 单页记录](workflow/evidence/current/README.md#119-真实单页任务摘要) · [原生模板本地核对](workflow/evidence/current/native-template-preflight-20261204/README.md) · [1.21.9 首稿](workflow/audit-resolution-1.21.md#acceptance-1-21-9) · [1.21.10 上下文调整](workflow/audit-resolution-1.21.md#acceptance-1-21-10) · [私有源码仓库](https://github.com/QGdan/aippt-workbench)
