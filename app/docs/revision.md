> 历史与兼容接口记录。当前产品流程和范围以 [交付说明](../../交付说明.md) 及 [技术文档](../../AIPPT智能体技术实现文档.md) 为准。以下旧界面或人工审核步骤不作为当前使用要求。

历史源码与已提交报告可查 [Git 历史](../../archive/HISTORY.md)；旧本地测试二进制已清理，本页历史路径不作为恢复或操作入口。

# 页级与对象级修订

WF11使用 `RevisionPatch` 在当前 `project.json` 上发布新修订。它复用原生编译、Office渲染和审核，旧PPTX与当前可用构建指针保持到新稿审核通过。真实六页改稿、合成数据稿及范围见阶段报告（归档原路径：`workflow/evidence/WF11-review.md`）。

## 当前运行方式

在项目根目录操作。`baseRevision`必须等于当前项目的 `deck.revision`，对象ID可从 `project.json`、冻结构建的 `object-map.json` 或浏览器预览取得。`model --task revise`可返回候选补丁，也可人工编写；候选不会自动发布。

```powershell
.\app\pptflow.ps1 revise --project PROJECT --patch PATCH.json --dry-run
.\app\pptflow.ps1 revise --project PROJECT --patch PATCH.json
.\app\pptflow.ps1 build --project PROJECT
.\app\pptflow.ps1 preview --project PROJECT
.\app\pptflow.ps1 render --project PROJECT --build BUILD_ID --edit-probe
.\app\pptflow.ps1 audit --project PROJECT --build BUILD_ID
```

`--dry-run`执行相同的规格、素材、SVG转换引用和容量检查，返回旧值、新值及受影响页，不写项目。正式应用只发布规格修订，不调用模型或启动Office。随后按返回的build ID检查实际导图，补齐绑定该稿的视觉记录并再次audit。非目标页应结合规格差异和导图比较，不由“补丁成功”代替效果检查。

本轮可以直接核对的命令如下，示例只做预检：

```powershell
.\app\pptflow.ps1 revise --project experiments/wf11-revision/real/project --patch experiments/wf11-revision/real/next-edit.example.json --layouts experiments/wf11-revision/real/layouts.json --dry-run
```

补丁中的操作按数组顺序执行。后一项找不到对象、越界、类型不符、容量超限、素材缺失或数值与已核验绑定冲突时，整个候选不发布。正式修订保存 `base-project.json`、`project.json`、`patch.json`、`layouts.json`、`changes.json`和带哈希的 `revision.json`。重复应用旧补丁会因baseRevision不符而失败。

## 操作与参数

| op | value | 支持范围 |
| --- | --- | --- |
| `setText` | 字符串 | text或shape的文字；headline同步页标题 |
| `setStyle` | 类型对应的字段对象 | text：已有主题`style`；shape：`style/fill/line`；connector：`color/widthPt`；image：`fit`；table：`fontSize`；chart：`chartType` |
| `setBox` | `x/y/w/h`中至少一项，单位pt | 带boxPt的对象；表格宽度变化按比例调整已有列宽，绑定连线由节点推导几何 |
| `replaceAsset` | 已登记assetId字符串，或`assetRef/conversionRef`对象 | 同类型image或svg；SVG必须同时给出固定转换报告及SHA256 |
| `updateData` | chart：`categories/series`；table：`rows` | 图表修改共享dataset，受影响页列出所有dataRef引用；保留数据ID、单位、报告期、合成标记和来源 |
| `replaceSlide` | `layoutId`和`slots` | 按选定目录重排一页，保留slideId、标题、主张、讲稿、来源页脚、标签及实际页码 |

```json
{
  "schemaVersion": 1,
  "baseRevision": 10,
  "operations": [
    {"slideId":"summary-real","elementId":"next","op":"setText","value":"下一步 / 补齐年度原始数据并复核统计口径。"}
  ]
}
```

改色使用主题色名或六位十六进制色值；文字通过已有主题样式选择字号、颜色和粗细，暂不接收任意独立字体样式。整页替换的elementId指定该页已有锚点（例如headline），不表示只替换此对象；新布局可能改变其他对象ID，后续操作必须使用新ID。

`--layouts`可指定自定义目录，目录与当前主题、画布必须匹配。模型候选校验也使用传入目录。已知角色槽位检查中文字符、显式行数及图表/表格容量；自由DeckSpec或未匹配到目录的对象仍需实际渲染。文字自动换行、字体和可见边界由Office与浏览器检查。本轮数字框在Office可见、浏览器不足高的案例说明两种渲染需要分别观察。

## 数据与恢复边界

`project.json`是修订后的当前内容和坐标来源。旧PlanningInput、layout-content及大纲是生成该旧版本的配方；再次plan/compose会按其输入重排，不能把旧配方当作包含新对象修改的当前稿。新研究事实或报告期应走ingest/plan核验后再编译，编辑器不会自动研究事实。

updateData后复核现有主张绑定与计算，数值不一致会拒绝发布。自由文字、表格措辞及没有绑定的数值仍需人工事实审阅，结构校验不能证明自然语言正确。本轮真实报告数值保持不变，数据更新用明确标注的合成样例测试。

可用构建切换复用已有命令：`audit --project PROJECT --build OLD_BUILD_ID`。只有旧稿的冻结文件、Office和视觉证据仍通过时才切换 `manifest.currentBuild`，当前 `project.json`仍保留最新编辑规格；这不是编辑状态回滚。再次对新build执行audit即可返回新稿。两次切换实测见记录（归档原路径：`experiments/wf11-revision/real/build-switch.json`）。

当前每次重新编译整套PPTX，记录影响页并比较非目标页；不声称已实现页级增量ZIP写出。SVG补丁作用于模块整体，图内子路径仍需通过转换源或PowerPoint编辑。并发写入和跨文件发布时强制终止尚无事务恢复保证，保留快照后核对再继续。

WF12补充：compose生成的页面保存可选`layoutId`；后续补丁优先用实际布局检查容量，避免把三栏变体按默认行式布局误判。旧页面未带layoutId时仍按role检查；如需可靠续改旧变体，应通过正确内容和目录重新compose/plan，或使用replaceSlide明确指定实际布局，不能仅凭role推断变体。见完整案例（归档原路径：`experiments/wf12-complete-report/README.md`）。
