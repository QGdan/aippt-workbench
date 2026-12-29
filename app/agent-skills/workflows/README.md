# workflows

默认入口 `presentation@85` 由 `agent/routes.py` 选择。`presentation-v85.json` 登记顺序与 Skill，`production-v85.md` 提供制作任务的专业指令。主模板确定后按大纲页查询原版与素材，沿用冻结记录。历史任务按创建时的修订回读。

[整稿设计规则](art-direction-v76.md)在路线选择后合入设计方法；工作流注册保持历史文件不变。

`production-v85.md` 用于当前新建首稿，运行时按资源或章节角色裁剪。`production-v84.md` 用于 @84，`production-v83.md` 用于 @83，`production-v82.md` 用于 @82，`production-v81.md` 用于 @81，`production-v80.md` 用于 @80，`production-v78.md` 仅用于 @78、@79 的同类任务。其他调用沿用 `production-v71.md`，角色分派和权限以任务快照为准。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/workflows` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [art-direction-v76.md](art-direction-v76.md) | 创意指导：从内容中找出只有这套稿件才成立的视觉语言 |
| [presentation-v10.json](presentation-v10.json) | 视觉设计、制作与自动精修 |
| [presentation-v11.json](presentation-v11.json) | 按目标设计与选页精修 |
| [presentation-v12.json](presentation-v12.json) | 完整设计与上游原生制作 |
| [presentation-v13.json](presentation-v13.json) | 模板工作区与原生视觉工具 |
| [presentation-v14.json](presentation-v14.json) | 成套设计模板与主题制作 |
| [presentation-v15.json](presentation-v15.json) | 成套设计模板与主题制作 |
| [presentation-v16.json](presentation-v16.json) | 按路线制作与定向修改 |
| [presentation-v17.json](presentation-v17.json) | 按路线制作与定向修改 |
| [presentation-v18.json](presentation-v18.json) | 逐页蓝图与一致发布 |
| [presentation-v19.json](presentation-v19.json) | 已保存稿定向续作 |
| [presentation-v2.json](presentation-v2.json) | 演示文稿制作与完善 |
| [presentation-v20.json](presentation-v20.json) | 逐页设计回读与定向续作 |
| [presentation-v21.json](presentation-v21.json) | 数据口径与同版交付 |
| [presentation-v22.json](presentation-v22.json) | 真实素材与首稿空间适配 |
| [presentation-v23.json](presentation-v23.json) | 按背景配色与实际页图可读性 |
| [presentation-v24.json](presentation-v24.json) | 观众页面与演讲者讲稿分开编写 |
| [presentation-v25.json](presentation-v25.json) | 首稿优先沿用选定的模板原页 |
| [presentation-v26.json](presentation-v26.json) | 按业务结论规划并落实整页前景布局 |
| [presentation-v27.json](presentation-v27.json) | 按观众问题组织主次并落实到可编辑对象 |
| [presentation-v28.json](presentation-v28.json) | 按实测字宽重排前景并核对整页视觉 |
| [presentation-v29.json](presentation-v29.json) | 跨区域编排与独立读图 |
| [presentation-v3.json](presentation-v3.json) | 演示文稿制作与完善 |
| [presentation-v30.json](presentation-v30.json) | 同排对齐与首稿信息层级 |
| [presentation-v31.json](presentation-v31.json) | 决策标题与证据边界 |
| [presentation-v32.json](presentation-v32.json) | 原生背景与可编辑 SVG 前景 |
| [presentation-v33.json](presentation-v33.json) | 标题权限与证据布局 |
| [presentation-v34.json](presentation-v34.json) | 保留原生组件与选择素材 |
| [presentation-v35.json](presentation-v35.json) | 原生组件保留与三栏文字适配 |
| [presentation-v36.json](presentation-v36.json) | 跨套原生组件选用与移植 |
| [presentation-v37.json](presentation-v37.json) | 候选组件预排版与自适应布局 |
| [presentation-v38.json](presentation-v38.json) | 真实文案候选预览与信息层级 |
| [presentation-v39.json](presentation-v39.json) | 整页构图对照与设计自检 |
| [presentation-v4.json](presentation-v4.json) | 演示文稿制作与完善 |
| [presentation-v40.json](presentation-v40.json) | 发布前调整与样张复看 |
| [presentation-v41.json](presentation-v41.json) | 单页资料合并与重点取舍 |
| [presentation-v42.json](presentation-v42.json) | 批量比较构图与自适应分栏 |
| [presentation-v43.json](presentation-v43.json) | 分配整页空间与首样语义强调 |
| [presentation-v44.json](presentation-v44.json) | 决策信息筛选与跨区组合 |
| [presentation-v45.json](presentation-v45.json) | 多来源原生组件与证据图比较 |
| [presentation-v46.json](presentation-v46.json) | 主视觉分层与实测复核 |
| [presentation-v47.json](presentation-v47.json) | 场景整合与封面实图比较 |
| [presentation-v48.json](presentation-v48.json) | 专业案例与内容关系驱动的布局 |
| [presentation-v49.json](presentation-v49.json) | 读者任务、内容关系与空间排版 |
| [presentation-v5.json](presentation-v5.json) | 演示文稿制作与完善 |
| [presentation-v50.json](presentation-v50.json) | 整页实图构图比较与素材适配 |
| [presentation-v51.json](presentation-v51.json) | 参考案例构图与整页复看 |
| [presentation-v52.json](presentation-v52.json) | 关系构图与原生部件适配 |
| [presentation-v53.json](presentation-v53.json) | 组合图形与案例风格迁移 |
| [presentation-v54.json](presentation-v54.json) | 信息组织与整页艺术指导 |
| [presentation-v55.json](presentation-v55.json) | 内容分组与跨行对齐 |
| [presentation-v56.json](presentation-v56.json) | 视觉节奏、图文归属与全稿一致性 |
| [presentation-v57.json](presentation-v57.json) | 视觉平衡与素材融合 |
| [presentation-v58.json](presentation-v58.json) | 跨区构图与图层精修 |
| [presentation-v59.json](presentation-v59.json) | 轮廓排版与多层合成 |
| [presentation-v6.json](presentation-v6.json) | 演示文稿制作与完善 |
| [presentation-v60.json](presentation-v60.json) | 双向排版与整页艺术指导 |
| [presentation-v61.json](presentation-v61.json) | 主视觉与数据证据协同构图 |
| [presentation-v62.json](presentation-v62.json) | 多组件构图与数据表达 |
| [presentation-v63.json](presentation-v63.json) | 决策焦点与证据编排 |
| [presentation-v64.json](presentation-v64.json) | 陈述数据与组织行动 |
| [presentation-v65.json](presentation-v65.json) | 证据与职责的阅读顺序 |
| [presentation-v66.json](presentation-v66.json) | 先拆分决策与执行，再分配空间 |
| [presentation-v67.json](presentation-v67.json) | 按需检索去重后的模板、原页和素材 |
| [presentation-v68.json](presentation-v68.json) | 按大纲查三库，选定后取夸克原件 |
| [presentation-v69.json](presentation-v69.json) | 按内容检索同套原页与标记素材 |
| [presentation-v7.json](presentation-v7.json) | 资料、大纲与可编辑演示 |
| [presentation-v70.json](presentation-v70.json) | 按大纲页查原页和素材，按原框制作 |
| [presentation-v71.json](presentation-v71.json) | 按页取证与跨模板原生素材适配 |
| [presentation-v72.json](presentation-v72.json) | 按页检索、原图对照和阅读校验 |
| [presentation-v73.json](presentation-v73.json) | 按读者任务选图与核对首稿 |
| [presentation-v74.json](presentation-v74.json) | 照片主体保护与原生图文选版 |
| [presentation-v75.json](presentation-v75.json) | 全景与局部取景的原生图文制作 |
| [presentation-v76.json](presentation-v76.json) | 设计优先：整稿视觉方向、结构选版与独立审美判断 |
| [presentation-v77.json](presentation-v77.json) | 从主证据到整稿节奏的设计工作流 |
| [presentation-v78.json](presentation-v78.json) | 主控派单、全稿指导和分章制作 |
| [presentation-v79.json](presentation-v79.json) | 以实际版面约束驱动的多 Agent 首稿 |
| [presentation-v8.json](presentation-v8.json) | 内容策划、AI制作与桌面精修 |
| [presentation-v80.json](presentation-v80.json) | 以真实代表页与设计合同衔接章节 |
| [presentation-v81.json](presentation-v81.json) | 多页正文按需试排与统一交付 |
| [presentation-v82.json](presentation-v82.json) | 按需加载模块化 Skill 的多 Agent 首稿 |
| [presentation-v83.json](presentation-v83.json) | 按需方法与真实候选交接 |
| [presentation-v84.json](presentation-v84.json) | 分章授权与文稿隔离 |
| [presentation-v85.json](presentation-v85.json) | 独立大纲与分章创作 |
| [presentation-v9.json](presentation-v9.json) | 分阶段方法与逐页可恢复制作 |
| [presentation.json](presentation.json) | 演示文稿制作与完善 |
| [production-v71.md](production-v71.md) | PPT 工作台 · 演示设计与原生制作 |
| [production-v78.md](production-v78.md) | 工作台执行角色 · 限定工作单 |
| [production-v80.md](production-v80.md) | 工作台执行角色 · 限定工作单 |
| [production-v81.md](production-v81.md) | 工作台执行角色 · 限定工作单 |
| [production-v82.md](production-v82.md) | 首稿工单：按职责加载方法 |
| [production-v83.md](production-v83.md) | 首稿工单：按职责加载方法 |
| [production-v84.md](production-v84.md) | 首稿工单：按职责加载方法 |
| [production-v85.md](production-v85.md) | 首稿工单：按职责加载方法 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
