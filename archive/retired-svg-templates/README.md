# 已退役的自制 SVG 模板

2026-12-07 归档经营判断、产品提案、研究答辩、编辑叙事四套资源。每套保存一份原型、模板清单和对应的 PowerPoint 样稿及预览。归档沿用原目录层级，便于对照历史任务中的模板 ID 和资源路径。

| 模板 | 源文件与素材 | 历史预览与样稿 |
| --- | --- | --- |
| 经营判断 | [business-review](app/template-packs/business-review/README.md) | [查看样稿](app/web/template-library/business-review/README.md) |
| 产品提案 | [product-proposal](app/template-packs/product-proposal/README.md) | [查看样稿](app/web/template-library/product-proposal/README.md) |
| 研究答辩 | [research-defense](app/template-packs/research-defense/README.md) | [查看样稿](app/web/template-library/research-defense/README.md) |
| 编辑叙事 | [editorial-story](app/template-packs/editorial-story/README.md) | [查看样稿](app/web/template-library/editorial-story/README.md) |

## 历史读取

历史任务从自己的快照读取冻结的版式与规则。工作台把已登记的旧预览和下载 URL 映射到本目录中的文件。新任务的制作入口与配色方法见[现行模板指南](../../app/docs/template-packs.md)和[配色说明](../../app/docs/presentation-color-guidance.md)。

## 重建来源

[整套样稿生成器](workflow/build-template-packs.py)和[编辑叙事单页生成器](workflow/editorial_narrative.py)随资产保存。脚本依赖项目 Python 环境和 PowerPoint，手动运行会更新相应的归档样稿。外部照片的来源与署名保存在[原素材登记](app/template-packs/editorial-story/sample-assets.json)。
