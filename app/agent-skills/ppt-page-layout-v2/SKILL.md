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
