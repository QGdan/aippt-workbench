# 成套模板接入与执行

当前默认工作流 presentation@14。模板包位于 app/template-packs，PPT-master 上游目录保持锁定。设置中的模板列表由包清单和旧结构版式清单共同生成，不在前端或Agent中硬编码新模板ID。

## 已有资源

经营判断、产品提案、研究答辩、编辑叙事四套项目自有设计包，每套包含10页有内容的可编辑样稿、10个对应原型和1个自由构图原型。四套共40页样稿、44个原型。另保留通用演示20种和图文叙事10种上游结构版式。两类资源在网页中分开标注，可筛选、搜索和预览。

样稿中数据明确标注为合成演示，研究包不包含真实实验结论。样稿用于判断设计，不作为Agent任务事实。每个总览、单页图和下载PPTX来自同一份实际PowerPoint导图。模板本身包含原生文字、图表和表格，不能把整页图片作为“可编辑模板”。

## 包结构

```
app/template-packs/<id>/
  pack.json
  templates/cover.svg
  templates/chart.svg
  templates/table.svg
  ...
  templates/blank.svg

app/web/template-library/<id>/
  preview.json
  template.pptx
  overview.png
  01.jpg ...
```

ID使用小写字母、数字和连字符，且与目录一致。pack.json包含schemaVersion=1、id、revision、title、description、categories、theme、rules和layouts。theme.colors包含paper、surface、ink、muted、accent、secondary、tertiary、line、soft、dark、inverse，使用#RRGGBB；theme.typography声明heading和body字体。layouts每项包含file（包内相对SVG路径）、title和role。自由布局的role为blank，供不适合预设的内容使用。

SVG使用现有1280×720原生结构契约：固定装饰分配到master/layout层，文字和原生数据载体使用直接根级占位槽位；多行文本保留一个text载体，用x/dy排列tspan，避免导出时拆成多个载体。包中只有设计信息，不声明Agent工具和执行权限。

preview.json包含renderer、packRevision、sourceFile和slides；每个slide有title与image公开路径。公开资源仅包含清单列出的PPTX、总览与单页图。不要把原始资料或配置文件放进公开目录。

## 执行链路

1. 网页保存当前项目的templateId，创建任务时传入API。选择成套包优先遵循其主题；自动选择时设计模型结合大纲与实际总览确定一套包。旧结构模板仍可使用。
2. 任务提交时冻结相关清单、原型SVG与总览图，并计算资源哈希。设计模型以图片通道读取总览；样稿图片不会混入文字上下文。制作模型只读取当前页原型及所需设计信息。
3. 固定母版/版式来自实际原型；标题和正文字体继承模板角色。原生图表系列、表头、网格、数字文字使用同一主题。模型负责内容和构图，宿主负责真实数据和原生对象导出。
4. 保有有效原生源的指定页修改与精修读取当前源项目保存的同一模板包，不用后来更新的同名文件覆盖旧任务。记录提供包ID、revision和resourceHash。用户桌面修改后的文稿仍以当前对象为准。

原生图表的Edit Data值、单位和报告期来自本次数据集。示例CSV没有参与本次任务时，不能从模板中带入其数值。

## 后续你提供模板时

- 如果提供完整结构包，整理为上述目录与清单、发布真实预览后即可被目录扫描发现，无需为每套模板改Agent工具代码。
- 如果提供PPTX，保留原文件和素材，先识别可复用的母版、版式和页面角色，再整理为模板包并导出同源预览。当前没有声称能无损自动重建任意外部品牌PPTX。
- 如果只有PDF、截图或总览图，可作为视觉参考，不能据此声称原生母版与图表已经可编辑；需要重建原生页型后再进入可套用的设计包。

现有四套内置包可用workflow/build-template-packs.py重建。这是内置模板构建脚本，运行会更新这四套自有资源，不扫描和覆盖后来提供的其他模板。

## 当前验证

实际PPTX检查覆盖四套样稿的图表数值、系列颜色、表头颜色、字体与原生母版；浏览器检查覆盖模板筛选、搜索、逐页/总览、下载、项目选择和制作请求templateId。真实模型验证记录单独放在experiments/themed-studio-20261201，不把这些确定性检查当作真实模型制作结果。

动画、旁白与任意外部模板的自动重建不在本轮。

可执行的视觉警告也会进入针对性返修。直接调用revise_slide修改有效模板源时，会在同一冻结包内只重新制作目标页；模板源因用户改动失效时继续保留当前对象，不覆盖用户稿。
