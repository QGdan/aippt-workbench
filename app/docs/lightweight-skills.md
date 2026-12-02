# 阶段 Skill 与工作流接入

当前默认 presentation@11，见 [完整技术文档](../../AIPPT智能体技术实现文档.md)。运行时方法与个人 Codex Skill 分开。

PPT-master 来源 [hugohe3/ppt-master](https://github.com/hugohe3/ppt-master)，固定提交 ecc52633e52b010b42cc74264500d5b8aadf170b、MIT。上游快照与哈希在 agent-skills/upstream/ppt-master，改编的方法在各 ppt-* 文件夹，清单为 stage-catalog.json。18 个当前方法覆盖资料、叙事、大纲、对话、视觉、原生制作、数据、图片、讲稿、局部改稿、检查和导出，包含新增桌面编辑与往返方法；另有模板、参考重建、动画旁白三个 reference-only 方法，不宣称这些工具已接入。

原有16个阶段方法为@3，新增看图精修与返修复查两个@2方法。每个包有完整SKILL.md、skill.json、method.json和provenance.json。stage_methods.method_context 选择阶段方法；production_bundle 排除内容规划阶段，供制作 Agent 使用。大纲/区域修改将相关方法放入模型上下文，Agent 的 invoke_skill 把 stageId、skillRef 与一个实际工具绑定。阶段可跳过或回返，没有固定审批顺序。

## 替换方法包

运行配置指定 skillRegistry，路径相对该配置。注册 JSON 含 defaultWorkflow、workflows 与 skills；每个 Skill 声明 directory、instructions 和 metadata。register_skill_pack 注册方法，DecisionDriver 决定调用，agent/tools.py 注册实现。更换生产方法不需修改画布、PPTX 编译或数据层。内容阶段需要相应 intake/outline/outline-refine 目标映射；不能只注册文件名便声称能执行新工具。

## 基础工具

- read_materials / generate_outline / revise_outline / save_outline：材料和内容阶段。
- create_deck / read_slide / revise_slide：原生文稿。
- generate_image：当前独立生图连接。
- inspect_build / review_slide：按需结构与实际页图意见。
- build_preview / render_office：PPTX、网页、Office/PDF。
- pptflow.native：独立 python-pptx SDK，不需要启动 Agent；可 create/open_deck、add_slide/add_text/add_shape/add_image/add_table、inspect/save，坐标 pt。

本实现移植制作方法并绑定现有工具，没有整体运行上游 SVG、模板、动画及视频脚本。新增工具时再扩展契约与注册表；不要让 Skill 调用不存在的能力。

## 桌面往返

ppt-office-handoff@3绑定现有读页、改页、编译和Office导图工具。原稿保存/导入由office_bridge与工作台端点处理，officeSource保留不可变原文件和映射；制作新稿时才清除这个来源。阶段完整方法在设置中展开只读展示，执行状态在进度栏与任务记录显示，不给网页增加审批链。

工作流productionProfile=visual-studio启用实际设计、制作与看图精修闭环；这不是按工作流版本号强制绑定行为。构图库与自由原生编排由design_library.py及planning/pages.py提供，质量循环在agent/polish.py，完整方法分析见[ppt-master-analysis](ppt-master-analysis.md)。

presentation@11的ppt-polish@2和ppt-visual-review@2增加目标感知与选页范围：精修器读取用户本次要求和与当前标题匹配的大纲页；reviewSlides限定实际诊断和修改。旧@1精修方法及presentation@10保留历史恢复。新构图库声明footnotePolicy=compact，去除等价状态词，保留来源和限定；旧目录默认preserve。
