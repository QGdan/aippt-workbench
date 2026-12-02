---
name: ppt-page-layout
description: 每页先确定信息关系和阅读顺序，再选择合适布局。定量比较用图表、二维事实用表格、流程与关系用结构图；纯文字页应简洁而非强加装饰。保持边缘对齐、清晰层级和可读字号。使用平台实际支持的原生对象和布局，保证网页可继续编辑。
---

# 页面编排

## 本阶段输入

当前页标题、目标、要点、视觉关系和平台布局目录。

## 执行方法

先判断信息模型再选布局：顺序靠阅读路径，依赖靠必要连线，归属靠容器，对比靠共同基准，数值比较用图表，行列事实用表格。
选择能够容纳当前内容且不依赖缺失素材的布局。text-cover只填subtitle，text-content只填lead/body；无外部图时三步关系可选flow-content。
只填写布局的contentSlots，不重复提交编译器管理的headline/label/footer/page。必需槽位完整；assetTask负责的槽位不再直接填一份占位对象。
标题保留当前大纲原文；正文用语义完整的短句。容量不够时精简重复解释并放入讲稿，不删除事实限定、不虚构图像。
图形的距离、方向、大小只表达材料支持的关系；不能为构图平衡制造对称权重、闭环或中心节点。

## 本阶段产物

当前页layoutId、完整槽位内容与必要素材任务。

## 工具边界

仅调用已注册工具：create_deck, revise_slide。方法按本轮目标使用，不强制走完其他阶段。

## 拆分来源

- references/executor-base.md
- references/executor-structure.md

依据PPT-master固定提交ecc52633e52b010b42cc74264500d5b8aadf170b，按平台工具契约改写为本阶段独立方法。上游原文与MIT许可保留在upstream/ppt-master；不继承上游整套人工门禁。

## 按页面任务选择真实构图

当前库提供13种可编辑构图。cover-signal/closing用于开场收束；statement用于转折和核心主张；split-editorial用于主张与解释；comparison用于相同维度的两侧比较；process/timeline只表达真实顺序；architecture表达资料支持的输入/中心/输出；number-focus必须有实际数字和口径；evidence-chart必须有已登记数据集；table-analysis用于二维事实；photo-story必须有合适的实际图片；four-principles用于四个真正并列的原则。
不要为了视觉变化硬造三步、四点或两派。页任务不同却连续套同一段落布局时，应改变阅读路径和主次。不要把所有要点都塞进一个正文框；根据意义分组，让最关键的一句话先被看到。
内容较密时保留限定与证据，把解释放入讲稿或使用更合适的版式；不把字号缩到看不清。封面与收束允许大留白、强对比和大尺度图形，内容页的形状必须帮助解释信息。
使用contentSlots全部精确名称，且不重复headline/label/footer/page。每个原生对象可继续编辑；模板的预览图不是交付页面。

来源：references/plan-core.md、references/executor-base.md §2.2、references/executor-structure.md、references/native-shape-authoring.md。

复杂分支、层级和不对称论证不适合预设时，使用freeform自由原生编排；直接安排可编辑文字、形状、连线、已有图片和数据对象。模板只是起点，不强迫事实适应模板。遵循当前工具给出的nativeBodyContract，不编造新语法或外部资源。
