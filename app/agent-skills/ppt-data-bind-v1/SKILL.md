---
name: ppt-data-bind
description: 用原表坐标登记可追溯数据集，保留分类、单位和报告期。
---

# 事实数据绑定

仅在本章有数据权限且需要新数据集时使用。已登记且选区、版本和口径相符则沿用。先直接读 `ppt_context(sourceId=…)` 的 `tables`，核对工作表、表头和原始单元格，按 `nextOffset` 补读。叙述、截图、公式表或含合并单元格的表不当作纯数值源。

1. 调 `ppt_map_data`，只传非空 `datasets`。每项写 `sourceId`、实际 `sheet`（无表名可省略）、`headerRow、firstDataRow、lastDataRow、categoryColumn、valueColumns`。行列从 1 起，首尾行均包含；分类非空且唯一，数值列为不重复的列号数组，排除分类列。只选坐标，值由宿主读取。
2. `unit` 仅填所选数值表头共有的完整单位。确有要求且支持同类换算才用 `targetUnit`；百分比不是百分点。`period` 仅用于同一列每行共有的真实期间值。逐月序列让月份作分类，省略全局期间。
3. 收到 `data_registered` 后，对照 `datasets` 中的 `categories、series、unit、period、sourceRefs`，保留 `synthetic` 标记。将核准的 `datasetId` 交制页方法作 `dataRef`，不要拿 `sourceId` 代替。

分类重复、单位混杂、来源变化或读数失败时，报告表名、选区和冲突；不自行合计、补零、换源或编造数据集。
