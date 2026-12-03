# 证据台账、逐页大纲与素材任务

历史源码与已提交报告可查 [Git 历史](../../archive/HISTORY.md)；旧本地测试二进制已清理，本页历史路径不作为恢复或操作入口。

WF09 将明确编写的 `PlanningInput` 校验为可编译项目，供人工或后续模型共同使用。`plan` 本身不调用语言模型，也不从文档自动推导科学结论；WF10的 `model/run` 可将模型候选接到本接口。

这是兼容 CLI 的证据台账接口；当前网页制作入口见 [工作台](workbench.md)。下面路径是自建项目的示意，不是已保留的研究项目：

```powershell
.\app\pptflow.ps1 plan --project work --input work/planning-input.json
.\app\pptflow.ps1 build --project work
.\app\pptflow.ps1 preview --project work
.\app\pptflow.ps1 render --project work --edit-probe
.\app\pptflow.ps1 audit --project work
```

`plan` 成功会新建项目修订；重复运行也生成新修订。WF09比较基线固定为 六页 PPTX（旧二进制测试样例已清理），原样规划重放可使用冻结修订中的base-project、plan-input、theme和layouts。历史 WF07/WF08/WF09 证据脚本及日志绑定当时快照（WF09为17份Schema），不作为新版本当前工程重建入口；当前模型执行链、真实模型稿及阶段复核见 [WF10说明](model-pipeline.md)。

`plan` 默认使用 `research-editorial` 主题与布局，可传 `--theme`、`--layouts`；`catalogRef` 必须匹配选定目录版本。退出码：成功 0，缺必需材料或主文超时 1，格式、引用或容量错误 2。

输入包含 `catalogRef`、`narrative`、`ledger`、`slides`、`assetTasks`，可附 `brief` 覆盖本次汇报需求。完整字段以 `app/src/pptflow/planning/models.py` 和生成的 JSON Schema 为准；可复用的独立合成示例见 [test_planning.py](../tests/test_planning.py) 的临时项目输入；旧真实研究输入已清理。

主张按 `fact`、`calculation`、`inference`、`assumption`、`synthetic` 保存。数值事实可用 `datasetBinding` 的 `datasetId`、`seriesIndex`、`categoryIndex` 绑定数据标量，自动继承数据来源；声明值、单位和时间不得与数据集冲突。正文事实记录为 `verified` 时，必须有可匹配已导入来源块或数据集的 `evidence`，以及明确的 `reviewNote`。该字段是来源核对记录，不能替代真实的来源阅读。

计算用 `{claim-id}` 引用输入：

```json
{
  "claimId": "recount-share",
  "text": "按城市数重算的达标占比",
  "kind": "calculation",
  "inputs": ["city-attained", "city-total"],
  "formula": "{city-attained}/{city-total}*100",
  "precision": 2,
  "unit": "%",
  "period": "2024"
}
```

仅支持有限数值、四则运算、括号和一元正负号，不执行函数、幂运算或 Python 表达式。检查引用一致、循环、除零及非有限结果；结果按 `precision` 取整。仅全部输入为已核实事实或计算时，计算才能继承 `verified`，推断与合成输入不能升级为真实事实。这只证明指定运算可复现，不证明单位、时间或因果关系科学成立。

完全相同 `metric/scope/period/unit` 下的不同事实值形成冲突。台账 `conflicts` 保存 `claimIds`、原因、可选 `adoptedClaimId` 和非空 `decisionNote`；保留未采纳主张，不覆盖原数值。此检测不会自动合并同义指标或识别未填写的语义口径。冲突会向计算依赖传播。

每页声明 `objective`、`headline`、`speakerNotes`、`durationSeconds`、`section`、`claimIds` 及实际 `slots`。文本槽位可绑定主张：

```json
{"type":"text","claimRef":"city-share","field":"value","decimals":1,"suffix":"%"}
```

`field: text` 使用主张原文，`value` 使用数值；引用必须属于当前页。主文时间不超过 Brief 的分钟预算，附录另计。未核实事实不能进入主文；附录待核对事实须有明确限定。推断、假设、合成数据必须带 `qualifier`，审核标签与证据进入讲稿，必要业务限定仍须在实际正文中表达；不能把内部证据标签强制变成可见页脚。模板容量仍按现有 `compose` 检查，超量要求改写或拆页。

素材任务指定页、用途、必需性与支持主张，可选布局 `slot`。原生图表绑定数据集，真实图表至少有一个与该数据集绑定的支持主张；合成图必须明确合成主张。表格用 `ClaimCell` 绑定主张数值，图片使用已登记资产，SVG 使用固定转换报告及哈希。关系图任务当前只记录缺口，需现成 SVG 或后续布局实现。没有布局槽位的可选缺失素材可以保留；必需任务或实际槽位缺内容时返回 `needs_materials`，不以装饰图填补。

每次候选保存在 `work/plans/<runId>/`，包含输入、台账、大纲、素材任务、布局内容和结果。成功时通过现有组合发布逻辑创建 `work/revisions/<revision>/`，冻结以上产物及主题、模板、前置项目、最终项目，`composition.json` 绑定所有文件哈希。最后替换 `project.json`，同步根目录 `claims.json`、`layout-content.json`；根目录 `planning-input.json` 是当前人工可编辑输入。失败不替换项目或可用构建指针。`build`、`render`、逐页目视记录及 `audit` 沿用原流程；只有最终审核通过才推进 `currentBuild`。

实际样例有 9 项事实、3 项计算、3 项带限定的解释，主文 280 秒，附录 40 秒。CSV/XLSX 是同一官方段落的人工校对转录；PM2.5 年度原始序列缺失，保留报告图像。`30.2%` 对应 2016–2024 报告口径，未另核跨年样本一致性。完整结果见 阶段报告（归档原路径：`workflow/evidence/WF09-review.md`） 和 可读大纲（归档原路径：`workflow/evidence/WF09-outline.md`）。
