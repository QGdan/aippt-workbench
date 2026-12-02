# 真实材料接入（WF08）

入口为 `pptflow ingest`。先初始化含 `project.json` 的项目，再导入来源；解析结果加入同一份 Project，现有编译器、主题和预览继续读取它。解析完成表示结构可用，事实是否可用于讲稿仍由后续证据台账记录。

## 本轮实际验证

材料是生态环境部公开发布的《2024 中国生态环境状况公报》。原件 `work/sources/mee-2024/report.pdf` 共 150 页、63,603,604 bytes。本轮选中 **pageIndex 10–15，物理页 11–16，印刷页 07–12**。原件来源 URL、SHA256、选页和解析结果绑定见 `work/sources/mee-2024/selection.json` 及 `workflow/evidence/WF08-ingest-results.json`。

这六页有清晰可见中文，本地文字层提取为零。不能据此认定空白页，也不能仅凭此断定为扫描件。本轮采用已保存的 xparse 免费接口结果（CLI v2.0.2，响应 schema 1.4.0），按其坐标在原 PDF 本地裁片。选页副本 2,804,108 bytes；未重复调用服务。最终导入 47 个内容块、10 张图像和 1 张被识别为公式的标题裁片。原图1-5分成四张地图，关联同一图注。

从物理页11正文人工校对转录：达标城市222个、65.5%，超标城市117个、34.5%，2024年，共339个地级及以上城市。CSV 和 XLSX 是同一段正文的两种派生文件，不能作为独立证据。两种格式各导入城市数、占比两个数据集，所有数据集回指文件单元格以及原PDF的段落/区域。详见 `work/sources/mee-2024-derived/transcription.json`。

两页接线验证稿在 `experiments/wf08-ingest-smoke/project/`，含原生柱图、表格及独立证据图片。实际 PowerPoint 的5项编辑保存重开、嵌入XLSX与图表缓存核对和逐页目视检查通过。主项目可用稿继续指向 WF07 八页样稿；WF08 只给主项目增加资料。

## 接口与格式

在根目录运行；PDF 额外依赖 `python -m pip install -e "./app[ingest]"`。CSV/XLSX/图片接入使用已有基础依赖。`doctor` 仍是编译与 Office 环境检查；PDF 缺少 PyMuPDF 时需安装此额外依赖。

```powershell
.\app\pptflow.ps1 ingest --project .\my-project --file .\report.pdf --source-id report-v1 --origin "来源 URL 或材料说明" --selection .\pages.json
.\app\pptflow.ps1 ingest --project .\my-project --file .\data.xlsx --source-id data-v1 --origin "作者提供的数据" --selection .\data-selection.json
.\app\pptflow.ps1 ingest --project .\my-project --file .\figure.png --source-id figure-v1 --origin "作者提供的原图"
```

不传 PDF selection 时处理全部页；正式材料宜先选页检查。`pageIndex` 从0计数，`physicalPage` 从1计数，`printedPage` 是明确提供、经原页核对的字符串，不自动猜测：

```json
{
  "schemaVersion": 1,
  "sourceSha256": "原件的64位小写SHA256",
  "pages": [{"pageIndex": 10, "printedPage": "07"}]
}
```

上例哈希文字是说明，需替换为真实哈希。OCR 导入另外要求 selection 的 `inputPdfSha256`、`resultSha256`，并传入原始响应与对应选页PDF：

```powershell
.\app\pptflow.ps1 ingest --project .\my-project --file .\report.pdf --source-id report-v1 --origin "来源说明" --selection .\ocr-pages.json --xparse-json .\saved-response.json --provider-pdf .\excerpt.pdf
```

服务核对三份文件哈希、选页数量、逐页尺寸和低分辨率渲染相同、响应页成功状态及内容存在，防止把别的页面定位到原件。哈希绑定说明文件对应关系，不代表OCR内容已校对。CLI不发起远程OCR；如需新解析，先评估材料能否交给外部服务，再取得响应并导入。

CSV/XLSX 的数据选区是显式文件，示例对应本轮派生文件：

```json
{
  "schemaVersion": 1,
  "datasets": [{
    "datasetId": "air-count",
    "sheet": "达标情况",
    "categories": "A2:A3",
    "series": [{"name": "城市数", "cells": "B2:B3"}],
    "unit": "个",
    "unitCell": "B1",
    "period": "2024",
    "periodCells": "D2:D3",
    "upstreamRefs": []
  }]
}
```

CSV的 `sheet` 为null；XLSX明确指定工作表。类别与数值必须为同一行范围的单列，类别不可空/重复；不自动聚合、补零、去百分号或千分位。`unitCell` 为单位原格或末尾形如“城市数（个）”的表头；`periodCells` 每行须与声明的同一个报告期一致。此版不推断不同系列单位、不自动处理多期长表。公式与合并格可留存在DocIR中，但不能进入数据选区；须先明确计算并导出纯值。未传选区时只导入表格，不擅自生成数据集。

派生文件的 `upstreamRefs` 可写已导入原件的 Locator。带 paragraph 的引用须与已有内容块的完整定位匹配。输入资料中的指令一律属于资料内容。

## 产物、坐标与失败处理

- `sources/<sourceId>/<sha256>/<filename>`：外部文件副本；项目内已有原件按原路径复用并绑定哈希。成功发布的来源ID不可覆盖，更新原件需新版本ID。
- `docir/<sourceId>/<runId>/`：输入清单、选区、项目修改前后快照、document/tables/datasets/report；OCR另存原始JSON和选页PDF；assets保存原页预览及裁片。
- `project.json`：完整校验所有引用、文件和哈希后，以文件替换方式更新。失败和needs_ocr保留报告，不发布内容、不修改当前PPT构建指针。每次运行独立，允许排查后重试未发布的来源ID。
- PDF `region`：原页左上角为原点，pt为单位；XLSX/CSV：sheet+cell；图片：原图像素坐标。预览图只作核对，不自动入资产清单。
- `DocBlock.rows` 保存表格文本与空值，`assetRef` 关联裁片，`issues` 保留OCR/公式问题；`Asset.locator` 保存来源区域；`Dataset.period` 保存口径。这些字段已导出到JSON Schema。

导入状态 `parsed` 的CLI退出码0，`needs_ocr` 为1，校验失败为2。`needs_ocr` 不是解析成功或空页结论。来源中原有文字、图、标题可能重复，跨页语义合并留给后续步骤。

## 复现与已知边界

```powershell
python -X utf8 workflow/prepare-wf08-materials.py
# 已保存的两页项目可直接检查；下面的 prepare 只用于首次生成独立项目。
python -X utf8 workflow/prepare-wf08-smoke.py
.\app\pptflow.ps1 build --project .\experiments\wf08-ingest-smoke\project
.\app\pptflow.ps1 render --project .\experiments\wf08-ingest-smoke\project --edit-probe
# 查看实际PNG并绑定视觉记录后再执行：
python -X utf8 workflow/build-wf08-evidence.py
```

`prepare-wf08-materials.py` 复用已保存PDF和OCR，不联网；已发布来源跳过重导。`prepare-wf08-smoke.py` 对已有项目明确报错，避免覆盖已审查的验证稿。重新构建会有新哈希和render，需要重新看图并填写该构建的visual-review；不要复制旧签字。阶段证据脚本只检验本阶段明确的样本。

原生文本型PDF的中文、表格、空格、单元格区域和图像通过合成fixture验证；**真实六页没有传统表格**。OCR公式裁片只是PM2.5标题，不等于复杂公式支持。尚未验证复杂公式数学等价性、多栏跨页自动合并、任意扫描论文准确率。Docling未安装、未实测，仍为后续比较候选；DOCX接入、自动主张/大纲和模型调用不在WF08实现范围。图片裁片的像素内部保持图片编辑边界。

历史WF07证据脚本面向当时的冻结规格；如今主项目已增加资料，不能把“与WF07输入完全相等”作为当前阶段条件。WF07构建的快照、资源和已有审查记录仍保留。
