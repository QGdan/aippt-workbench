# 阶段方法与执行引擎

默认presentation@14，共五个核心Skill，详见[阶段清单](../agent-skills/README.md)和[完整技术文档](../../AIPPT智能体技术实现文档.md)。运行时方法与个人Codex Skill独立。

PPT-master固定提交ecc52633e52b010b42cc74264500d5b8aadf170b，完整Skill与资源在app/vendor/ppt-master；入口、脚本和许可保持上游内容。stage_methods.method_context将资料、大纲和聊天映射到planning，局部修改与看图返修映射到refinement，桌面往返映射到delivery。production_bundle不携带内容规划方法。旧方法不原地覆盖。

productionProfile=ppt-master选择upstream_studio适配器；create_deck会执行共享视觉计划、按需生图、逐页SVG创作、官方检查、官方原生导出、导入对象映射及全稿看图返修。SVG是设计源；交付的是原生文字、图形、路径、图片等对象，不是整页位图。1.11.0新任务按用途加载上游参考的完整章节并记录哈希，保留实际导出契约；结构化蓝图、冻结原文回查与上下文统计见[实现说明](studio-context.md)，旧请求仍按冻结输入恢复。

上述为SVG重构路径。明确选择mode=native-pptx包时，按包声明的能力进入原版路径。旧绿金包用native_template.py填字；蓝金包由Codex调用template_adaptation.py，仅替换声明内容区，复用现有原生导出，不重画原版固定设计层，详见[原版适配](original-template-adaptation.md)。当前1.14.0保留两种路径，原版保持与重构质量分别验证；本轮上下文优化主要用于SVG路径，详见[技术交接报告](../../技术交接报告.md)。

build_preview对具有匹配设计源的稿件使用同一看图重设计链路；用户已修改稿件时，旧SVG失效，改用当前Office对象的修改路径，保留用户修改。reviewSlides限制返修页。已有create_deck结果不需要再次生成。

## 替换与扩展

运行配置skillRegistry可登记defaultWorkflow、workflows和skills；Skill声明的工具必须在agent/tools.py实际注册。DecisionDriver与制作适配器分别负责决策与执行。核心工具包括read_materials、generate_outline/revise_outline/save_outline、create_deck/read_slide/revise_slide、generate_image、build_preview/inspect_build/review_slide/render_office。独立pptflow.native提供python-pptx基础创建与检查能力。

上游动画、TTS和视频脚本随版本保留，未接入默认网页流程；模板库提供四套设计包和两套结构版式，共70张内置预览。SVG路径实际执行母版/版式/槽位契约；本机私有原版包单独管理，不宣称自动套用任意外部品牌母版。

## 模板与数据工具

presentation@14通过templateWorkspace=true启用实际模板工作区。native_workspace.py复制原型固定层与槽位身份，解析nativeObjects中的preset/icon/chart/table请求，执行官方预设助手、真实图标路径和源数据绑定。图表支持原值标签、金额轴与主刻度，表格保留分类列和报告期；官方导出启用native-charts-and-tables。data_mapping.py让模型选实际单元格，程序读取和验证数值、单位及报告期，不接受模型编造数值。

原型图、图片二进制与模型文字上下文分开：design_svg将前页图片改为已登记asset ID；保存的原始SVG仍保留真实图片。旧过大失败请求原样保留，只为未完成页建立精简上下文。

1.7.0默认presentation@14，在templateWorkspace上通过templateThemes启用项目自有设计包。整体设计、原生制作、精修返修、交付方法为@3，资料与大纲保持@1。包资源按任务冻结、按页读取；主题进入图表表格与Office主题，不增加审批或强制逐阶段点击。
