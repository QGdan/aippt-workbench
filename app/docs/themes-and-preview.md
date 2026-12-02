# 科研主题、角色模板与离线预览

旧证据已收入[本地恢复包](../../archive/README.md)；本页标注的归档原路径用于恢复，不是当前操作入口。

当前主题是 `research-editorial@1`，画布 960×540 pt。主题定义微软雅黑、深绿/浅纸色、两色数据系列和固定字号；布局库 `research-editorial@1` 定义六种角色。布局模板实例化为已有的 DeckSpec，继续使用同一个 PPTX 编译器。

| 角色 | 内容槽位 | 主要容量约束 |
| --- | --- | --- |
| cover 封面 | 标题、副标题、SVG 或图片 | 标题 48 字符/3 个显式行，副标题 65 字符/3 行 |
| section 章节 | 章节号、标题、范围说明 | 标题 44 字符/2 行，说明 95 字符/3 行 |
| method 方法 | SVG 或图片、说明、三个流程节点 | 说明 80 字符/4 行，节点各 6 字符；节点使用绑定连线 |
| results 结果 | 原生柱图或折线、核心数字、解释、口径 | 最多 5 类别、2 系列、标签各 9 字符 |
| comparison 对比 | 原生表格、结论 | 最多 5 行、4 列，单元格各 16 字符 |
| summary 总结 | 三项结论、下一步 | 每项 66 字符/2 行 |

除封面和章节外，标题共用 52 字符/2 个显式行的槽位。正文为 18–20 pt，标题 30–40 pt，图注和来源为 11–13 pt。容量是内容初筛，字符数含标点和拉丁字母，显式行数指换行符；实际自动换行仍需浏览器测量与 Office 回查。容量不足时改写、分项或拆页；程序不会缩字或截断。字号、坐标、表格字号和节点样式由模板控制，内容输入不能覆盖。

在项目根目录执行：

```powershell
.\app\pptflow.ps1 compose --project .\work --content .\work\layout-content.json
.\app\pptflow.ps1 build --project .\work
.\app\pptflow.ps1 preview --project .\work
.\app\pptflow.ps1 render --project .\work --edit-probe
.\app\pptflow.ps1 audit --project .\work
```

`compose` 在修改规格前校验全部替换内容与资源；成功后增加 deck.revision，在 `revisions/<revision>/` 保存原规格、内容输入、主题、布局、结果和哈希回执。失败输入保持当前规格。`--theme` 和 `--layouts` 可以选用自定义 JSON，但版本引用必须对应。`app/examples/research-content.json` 是当前八页科研样稿的内容示例，其资产与固定 SVG 转换引用依赖仓库中的 `work/`；它不是无资源的独立示例。通用最小项目仍用 `init --example`。

`workflow/prepare-wf07-project.py` 仅用于重放本阶段合成样稿：会改写 `work/project.json` 的 brief/数据集，并准备 `work/layout-content.json`、河流图片和内容示例。正常改稿直接编辑内容输入并运行 compose，不需要重跑该准备脚本；它不会改动工作流任务状态。

内容结构示例：

```json
{
  "schemaVersion": 1,
  "catalogRef": "research-editorial@1",
  "slides": [{
    "slideId": "chapter-one",
    "layoutId": "section",
    "headline": "研究问题与方法",
    "label": "第一章 / 研究设计",
    "footer": "来源说明或项目名",
    "notes": "本页讲稿",
    "claimIds": [],
    "slots": {
      "chapter": {"type": "text", "text": "01"},
      "scope": {"type": "text", "text": "用一句话界定本章任务。"}
    }
  }]
}
```

`preview --build <buildId>` 从对应构建的冻结规格、图片和规范化 SVG 生成 `preview/index.html`。它检查构建和资源哈希，不读取当前修改中的资产；HTML 内嵌脚本、样式和图片，可直接双击，移动目录后仍能离线查看。页面选择器、按钮、左右方向键/PageUp/PageDown 切换页码，外层容器随屏幕缩放，PPT 内部坐标保持固定。文字测量结果显示在页首，溢出文字框有虚线标记；这项测量发生在浏览器加载后。

图表浏览器层按相同 dataset 绘制示意 SVG，包含实际类别、系列和负值。它不复刻 PowerPoint 的自动坐标轴、标签布局或图例；页面明确标注最终以 Office 导图为准。受控 SVG 使用同版规范化素材，并去掉转换器添加的白色背景；原作者的背景保留。WF13起，新构建映射含sourceViewportEmu时，预览同步按源viewBox放置，避免宽扁模块被16:9测量留白缩小；历史构建按其原映射预览。字体度量和 Office 原生图形仍可能有差异。现有位图图片没有被声明为图内矢量元素。

开发者可用已固定的 Node/Playwright/Edge 检查离线页面：

```powershell
node app/node/preview/check.cjs workflow/evidence/WF07-browser-input.json
```

配置中的 `html`、`spec`、`output` 和 `edge` 需要指向目标构建与本机工具。脚本回查对象 ID、类型、顺序、pt 坐标、图片解码、导航、手机比例及横向边界，测量文字并输出截图。`browser-check.json` 绑定 HTML、规格和检查器哈希；不是最终 PPT 的视觉签字。实际 Office PNG、PDF、编辑副本及逐页检查仍使用原来的 render/audit 流程。

本阶段交付和限制见 WF07 检查报告（归档原路径：`workflow/evidence/WF07-review.md`）。当前WF08资料解析、WF09证据规划、WF10模型调用和WF12完整交付已验证；自动拆页仍未实现。

compose会把页面实际`layoutId`保存到DeckSpec，后续revise使用同一目录的相应槽位容量；role仍表示封面、方法、结果等页面角色。见WF12实例（归档原路径：`experiments/wf12-complete-report/README.md`）。
