# SVG 页内模块导入（WF06）

旧证据已收入[本地恢复包](../../archive/README.md)；本页标注的归档原路径用于恢复，不是当前操作入口。

`build` 现在支持 `svg` 元素。它引用登记的 SVG 资产和**明确的转换报告版本**，以可编辑组合放入指定槽位；组内文字、路径和独立图片保留来源映射。图层顺序由 `elements` 数组决定。

```json
{
  "id": "method-module",
  "type": "svg",
  "assetRef": "svg-controlled",
  "boxPt": {"x": 40, "y": 100, "w": 600, "h": 337.5},
  "conversionRef": {
    "path": "assets/svg-controlled/conversions/<conversionId>/conversion.json",
    "sha256": "该报告文件的64位SHA256"
  }
}
```

先用 `convert-svg` 转换资产，再将其指针中的 `path` 与 `sha256` 写入元素的 `conversionRef`。后续构建始终使用这个明确版本；最新指针的改变不会改变既有规格。

```powershell
.\app\pptflow.ps1 validate --project .\work
.\app\pptflow.ps1 build --project .\work
.\app\pptflow.ps1 render --project .\work --edit-probe
.\app\pptflow.ps1 audit --project .\work
```

`workflow/prepare-wf06-project.py` 可从保留的资产生成四页验证规格；它明确改写 `work/project.json`，只在需要恢复本阶段样例时运行。`workflow/build-wf06-evidence.py` 从最近构建收集真实 Office 证据和联系图，不自动签署视觉通过。

构建先验证源 SVG、转换报告和报告内全部文件哈希，再把依赖复制到 `builds/<buildId>/resources/svg/`。主稿由 PptxGenJS 写出，原生对象和连线先完成绑定；导入器再在槽位原位置替换成组合，保持原有图层和绑定关系。目标形状 ID 采用本页未使用的新编号，名称加元素 ID 前缀。图片复制到唯一媒体路径，重写关系 ID、相对目标和 Content Types，不覆盖图表工作簿或已有媒体。

模块按原始 SVG 的 viewBox 等比缩放、居中于 `boxPt`。导入器通过已冻结的 `measured.json` 还原源视口，消除转换器为测量增加的16:9画布留白；原作者在viewBox内部保留的留白仍然保留。字体、字距、边距和描边一并缩放，组合的子坐标单位与幻灯片单位保持一致。WF13用宽扁流程图发现并修复了此前按完整测量画布放置时图形和文字被缩小的问题。低于 PowerPoint 1 pt 下限的文字仍拒绝导入。

`object-map.json` 在 SVG 元素下记录：

- 转换报告、模块和源对象信息，以及本次构建内冻结的全部资源哈希。
- `moduleCanvasEmu`、`sourceViewportEmu`、`uniformScale`、`groupTransform` 和移除的转换器画布对象。
- `children` 内的 `sourceId`、`ancestorIds`、原模块 ID/名称、目标页 ID/名称、对象种类和文字。
- 图片迁移前后部件、关系 ID 与媒体内容哈希。

`render --edit-probe` 回读全部导入子对象及文字，在副本修改一个 SVG 文本、一个有填充的二维路径节点及颜色、一个 SVG 图片，并移动每个模块；原生图表和绑定连线继续按原流程检查。PowerPoint 会在修改子对象后重算组合外框，整体移动以子对象位置保存重开结果判定。编辑后的实验副本用于验证可修改性，不代表美化成品。

当前支持由 WF05 产出的单页、平铺文字/自由路径/内嵌 PNG 或 JPEG 模块。移除转换器额外生成的全画布白色矩形，SVG 自身的背景路径保留。遇到未映射对象、外链图片或其他关系明确失败；失败不替换当前可用构建。模块中的内部端点引用会随 ID 重写，但已测 SVG 流程连线本身是路径，不因此获得 PowerPoint 端点绑定语义；主稿绑定连线由原生编译器生成。

此阶段未实现任意外部 PPTX 的母版、主题、图表、动画和嵌套组合融合，也未扩大 WF05 的 SVG 特征支持范围。小号图片模块用于验证重复导入，图注不适合作为放映正文。现有支持边界同时见 [SVG 说明](svg-support.md)；实际结果见 WF06 阶段报告（归档原路径：`workflow/evidence/WF06-review.md`）。

WF13的同稿结果与局部修订成本见[场景对比](scene-routing.md)。新构建采用源视口，历史已冻结PPTX/PDF保持原样；重新构建历史工程可能使SVG模块尺寸较旧稿增大，需要按实际导图检查。浏览器预览读取构建映射：带`sourceViewportEmu`的新构建同步使用源视口，旧构建继续保留原画布放置方式。
