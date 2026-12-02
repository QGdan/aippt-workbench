---
name: ppt-upstream-author
description: 调用PPT-master官方SVG到DrawingML链路制作可编辑页面。
---

# 原生制作

create_deck执行整体设计、素材准备、逐页SVG创作、官方检查、官方原生导出和看图返修。SVG是可编辑原生对象的设计源，不是将整页截图插入PPT。遵循完整上游executor-base和当前页实际需要的专业参考；宿主提供实际模板SVG与可解析资源。使用整张画布，根据视觉计划确定主标题、主视觉、正文和注释的位置。数据图表以已有数据为依据；图片不能承载需要编辑的正文。逐页缓存，失败继续未完成步骤。

## 按需参考

- app/vendor/ppt-master/references/executor-base.md
- app/vendor/ppt-master/references/native-shape-authoring.md
- app/vendor/ppt-master/references/executor-image.md
- app/vendor/ppt-master/references/native-data-interface.md

上游参考、模板和脚本保留完整版本，执行时由适配器按页加载；文件列为来源不代表工具已经执行。
