# editorial-story

本目录保留退役旧包的历史资源与风格样本，供已有冻结任务读取和样本检查；不作为新任务默认或手选制作入口。当前默认按配色规则自由构图，夸克原版仍可选，见[模板说明](../../../../../app/docs/template-packs.md)。

当前模板独立修订为 `editorial-story@2`，仅第 9 页 narrative 改为编辑图文跨页；其他 9 页样稿保持原生部件与预览字节。历史任务继续读取其冻结 SVG 和资源，不回写旧快照。

运行 `python -B -X utf8 archive/retired-svg-templates/workflow/editorial_narrative.py --output experiments/<新的单页输出目录>`，仅构建并通过实际 PowerPoint 导图一页，再将该页的原生依赖部件合并到库内样稿，更新第 9 页 JPG、overview 与预览元数据。现有 `build-template-packs.py` 对本包委托同一入口，保留其余页面。输出目录必须尚无 render 子目录；维护环境需要已有 Python 依赖及 PowerPoint，不调用模型。

主图片槽为 `main-photo`，类型 `picture`，唯一 carrier 为 `image`，边界 `40 48 768 576`，4:3，按 `xMidYMid slice` 适配。右栏 `864–1240`，照片与正文间距 56；宋体标题、正文、照片下方图注均可替换。模板 SVG 仅含图片 token，不嵌示例照片；实际任务须绑定当前任务素材，并同步改写图注，不把模板样图当业务证据。

演示只用 [sample-assets.json](sample-assets.json) 登记的 NASA/JPL-Caltech PIA24428 照片，官方 JPEG 字节与 SHA256 固定，当前样稿为原比例、未改色、未裁切。源码版式归项目所有；外部照片适用记录中的 JPL 使用政策，保留署名，不暗示 NASA 背书。

<!-- directory-inventory -->

## 目录、版本与调用

`archive/retired-svg-templates/app/template-packs/editorial-story` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../../../../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`pack.json`，标识 `editorial-story`，修订 `2`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [templates/](templates/README.md) | 子目录职责、文件与调用说明见入口。 |
| [pack.json](pack.json) | 品牌叙事、文化内容与观点表达。暖纸、陶红与墨黑，大字引题、留白分栏和章节色面。 |
| [sample-assets.json](sample-assets.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [sample-perseverance.jpg](sample-perseverance.jpg) | 资源或配置文件。 |

本目录保留迁移时的文件索引。归档维护说明见[归档入口](../../../README.md)。

<!-- /directory-inventory -->
