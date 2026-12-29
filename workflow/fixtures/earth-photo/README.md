# 地球影像导读 · 单页图文输入

[case.json](case.json) 只含一页 `P01`《奔月途中，回望地球》。活动策划为合成案例，照片和拍摄背景来自 NASA。读者可对照照片辨认非洲海岸线、南半球云层和南极冰盖。活动尚未举办，照片不能证明活动成效。

## 资料来源

- `activity` 对应 [brief.md](brief.md)。简报和大纲沿用 `experiments/editorial-live-one-page-20261205/` 中的 `brief.md` 与 `outline.json` 的单页内容，保留原受众、讲述时长和观察要点，去掉旧任务的制作指令。
- `earthphoto` 对应 [apollo17-earth.jpg](apollo17-earth.jpg)。照片逐字节复制自同一实验目录，未裁切或转码。该目录的 `source.json` 记录了[照片说明](https://images.nasa.gov/details/as17-148-22727)、[1920×1920 JPEG 下载地址](https://images-assets.nasa.gov/image/as17-148-22727/as17-148-22727~large.jpg)和[使用指南](https://www.nasa.gov/nasa-brand-center/images-and-media/)。署名为 NASA / Apollo 17 crew。

## 图文页选版

[visual-brief.json](visual-brief.json) 是原大纲的人工短文版本。`subjectBox` 用图片宽高归一化后的左、上、右、下边界表示不可裁切的主体区域。`context` 提供可单列的拍摄背景，`items` 是三条观察，标题与正文分开。[本地选页工具](../../try-template-reuse.py)与[验证脚本](../../check-codex-ppt-live.py)的 `--photo-subject` 可读取该区域。后者仅按来源摘要绑定标记，不导入人工文案、版式或选择答案。

[双页输入](photo-pair.json) 用同一张原照观察全景和南部局部，不复制媒体。`--photo-pair` 在明确多页授权下用于这个例子，与单页 `--photo-subject` 互斥。大纲与取景区域是给定输入，不宣称由制作模型自行选定。

## 使用范围

`P01.sourceIds` 引用上述两份资料。文件路径相对于本目录，`sha256` 按文件原始字节计算。`case.json` 的 `outline` 可作为 `OutlineSnapshot.outline` 传入，运行时再按当前项目填写来源指纹和快照元数据。

`presentation@24` 把署名、素材编号、来源和活动状态说明放进对应页讲稿。主题、模板和版式由制作时决定。本目录仅提供业务输入，不含历史演示文稿、渲染图或验收结果。

<!-- directory-inventory -->

## 目录、版本与调用

`workflow/fixtures/earth-photo` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [apollo17-earth.jpg](apollo17-earth.jpg) | 资源或配置文件。 |
| [brief.md](brief.md) | 地球影像导读｜合成科普活动策划 |
| [case.json](case.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [photo-pair.json](photo-pair.json) | 从太空看地球 |
| [visual-brief.json](visual-brief.json) | 地球影像同页选版用的人工内容提炼，独立于原始大纲。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
