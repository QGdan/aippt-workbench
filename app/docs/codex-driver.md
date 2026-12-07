# Codex驱动与PPT MCP

工作台增加`driver="codex"`，由本机Codex CLI负责决策、上下文和工具调度。PPT MCP直接调用现有制作内核，不调用自研Agent的`create_deck/revise_slide`决策循环。旧原生驱动已冻结在 `frozen/native-agent-1.16.0`，不作为当前在线驱动；历史任务记录继续可读取。

## 使用

在工作台“设置→主模型”选择“Codex · PPT工具”，仍使用下方保存的主模型和独立生图连接。先保存内容大纲，再生成PPT；原有任务按创建时的驱动继续，后续改稿轮次继承父任务驱动。CLI仍通过工作台API提交：

```powershell
python -m pptflow agent start --url http://127.0.0.1:8080/p/<项目ID>/ --request request.json --wait
```

`request.json`在原有任务参数中增加`"driver":"codex"`；完整制作使用`mode="create"`和当前`outlineRevision`，指定页改稿使用`mode="improve"`及`reviewSlides`。网页大纲制作与智能体精修入口共用驱动选择；框选快速修改仍使用既有建议服务。

本机需已安装Codex CLI和Node。本轮接入针对已安装的0.89.0验证，不修改用户全局Codex配置或自动升级。驱动为任务建立独立CODEX_HOME，通过本机临时接口使用工作台内存连接；上游密钥不写入CLI配置，不交给模型或MCP进程。Chat Completions连接使用该版本支持的chat协议；Responses连接使用responses协议，后者未在本轮真实提供方验证。升级Codex版本后需核对协议兼容。

## MCP公开入口与内部工具

### 本地专业配色与前端接口

`GET /api/design-library` 在既有 `styles`、`upstream`、`compositionStyles` 外增加 `paletteProfiles` 列表。每项为 `{id,title,roles,guidance}`：`guidance` 是适用说明字符串，`roles` 的所有值均为实际 `#RRGGBB`，前端可直接用作色样。当前方案 ID 为 `slate-blue`、`pine-teal`、`warm-clay`、`night-blue`；前端以接口列表为准。该字段用于展示可用方案，本次未新增请求参数，也不复用历史 `designStyle` 参数。

角色包括 `paper/surface/soft/dark` 分层底色、`ink/muted/line`、单装饰强调色 `accent`、仅供不同数据系列的 `secondary/tertiary`、状态色 `success/warning/danger/info`，以及 `onPaper/onSurface/onSoft/onDark/onAccent` 成对前景。`inverse` 兼容原生表格表头前景，深色方案的强调底用深字，不能统一套白字。

新建 Codex 任务将 `firstDraftStyle` 冻结为修订 4。有模板时 `palettePolicy.mode=template`，保留各包原色与字体，按包记录 `contrastChecks`；缺主题先读原页，不补本地方案，低对比结果也不自动重染原版。无模板时 `palettePolicy.mode=local-profile`，保存完整 `profile`、选择理由、阈值、`contrastChecks` 和色盲冗余编码要求；该实际配色同时进入 `ppt_context(method=visualStyle)`、概览主题及原生图表/表格物化。字体继续使用工具现有默认微软雅黑。

选择顺序为：任务明确色彩方向（深色仅在明确要求深色背景时选用）、主题适用方向（医疗/生态/公共服务取松青，人文/文化取暖陶）、构图偏好（编辑叙事取暖陶）、默认石墨蓝。输入仅取用户目标、大纲标题和简报；请求有 `brief` 时优先取该简报，不扫描资料正文或页面证据。此为可复现的关键词策略，复杂或否定式自然语言仍需制作模型结合用户意图判断。

本地规则原创整合单强调色、语义状态与中性层次、底色/前景角色配对这些设计原则，不复制第三方模板或注册 Skill。普通文本至少 4.5:1；大字（18pt 常规或 14pt 加粗）和有意义图形至少 3:1。数值按不透明 sRGB HEX 计算，检查回执带角色、实测比值、阈值与通过状态。状态必须附文字和符号，数据系列必须用直接标签与线型/标记/纹理冗余编码；数值通过不代表已完成色盲模拟、整页实际视觉或投影验收。历史修订和缺少 `firstDraftStyle` 的任务维持原冻结数据，续接不回填新配色。

零模型定向验证：`$env:PYTHONPATH='app/src;app/tests'; python -B -X utf8 -m unittest test_codex_ppt.PaletteProfiles test_codex_ppt.FirstDraftStyle`。其中 API 测试直接调用生产 GET 处理器，不监听端口、不重启工作台。源码接口需在下次正常启动后加载；本次不声称 8080 已生效。

公开 MCP 目录仅有 `ppt_context` 和 `ppt_invoke_skill`。后者校验冻结 Skill、路线与可用工具后派发下列内部工具；表中工具不是全部直接公开的 MCP 入口。

| 工具 | 复用实现 |
| --- | --- |
| `ppt_context` | 概览与按sourceId/slideId/method读取的原文、冻结页、对象和参考；长内容显式分页 |
| `ppt_map_data` | `CellMap/resolve_map`，模型选单元格，宿主读取真实值 |
| `ppt_save_design` | 既有整稿设计及逐页蓝图契约 |
| `ppt_write_page` | `AuthoredPage/NativeObject`、原生图表/表格物化、资源替换 |
| `ppt_template_view` | 已导出的实际原版页图；不重新启动Office |
| `ppt_fill_template_page` | 原文字填充 + 声明内容区的现有原生对象导出，详见[原版适配](original-template-adaptation.md) |
| `ppt_generate_image` | 既有生图服务及工作台内存连接 |
| `ppt_patch` | 既有`RevisionOperation/revise_project`，校验指定页范围 |
| `ppt_publish` | 固定PPT-master原生导出、Office导入、编译、预览及实际导图 |
| `ppt_check` | 共用`check_presentation`；beforeBuildId可复用构建差异/实际页图比较，不调用模型 |
| `ppt_view` | 当前构建对应的实际PowerPoint PNG，校验导出证据后返回图像 |
| `ppt_record_review` | 制作智能体阶段自查声明；宿主分配轮次、保存问题及已读页图证据，无额外审核模型 |

MCP使用标准stdio JSON-RPC，由Codex启动`python -m pptflow mcp --url <本机任务会话地址>`。会话由工作台持有，临时令牌通过环境变量传入；工具绑定当前任务、项目和修改范围。它是工作台托管的MCP会话，尚未提供独立常驻、多用户远程服务。后续Claude Code可复用工具层与stdio适配，不需重写PPT内核。

工具schema由现有Pydantic契约生成，展开本地`$ref`和可选nullable包装，以适配旧版Codex CLI，否则其模型请求会把嵌套对象误传为字符串。运行时仍按原有契约严格校验。源码SVG只允许当前asset引用与内部片段，不接受外部URL或任意本地路径。

Chat Completions转发保留MCP文字回执，将tool消息中的图像移至随后user多模态消息，避免兼容接口忽略图像。原会话续跑使用`codex exec resume`，不重新创建会话或改写已有请求。指定页改稿上下文只发送目标页及引用的数据/图片、整稿标题摘要，不重复发送完整制作手册与范围外对象。

## 状态与检查

继续复用工作台任务、步骤、项目锁、版本冲突、取消/暂停和实际供应商用量记录。Codex原始事件与每次提供方请求/响应保留在任务`codex/`目录，MCP调用在任务记录展示。请求限制通过原有供应商用量入口执行；缓存字段缺失保持未知，不推算费用。

确定性检查直接用工具结果，实际视觉关系由Codex读取页图判断；没有固定整稿审核轮次或另一个审核Agent。完成稿必须有当前项目对应的PPTX/PDF；未解决的脚本错误保留attention。检查详情见[可复用工具](presentation-checks.md)。

当前MVP支持保存大纲后的自由原生制作和现有对象改稿，真实模型定向修改已验证原生标题；图表、表格、图片及关系图节点/组合的编辑保存由脚本副本实测。复杂关系图几何重构未做Codex定向验证。旧绿金原版填字属于历史原生驱动能力，不代表当前在线能力；新蓝金内容适配使用Codex；动画、WPS本体和Claude Code驱动不在本轮范围。中断后完成页面和图片保留，跨轮上下文复用仍需依据真实记录继续优化。

真实验证入口为 `workflow/check-codex-ppt-live.py`，默认只预览；当前授权后以单页合成输入通过工作台 API 和内存连接运行，不读取密钥。本地故障注入不计为真实模型验证。

1.12.1生成记录可查看保存的Codex设计、各阶段工具和实现服务，以及实际Office页图；改稿前版本需与冻结输入哈希一致。工具错误保存事件，后续模型请求保存operation；Codex决策请求仍单列。Office新收据区分实际导出与复用，历史记录不作追溯猜测。详见[流程审核](../../workflow/first-draft-quality-plan.md)。

## 1.13.0 上下文、对象参数与轮次

概览不再内嵌整套上游参考。sourceId、slideId、method每次选一个；json-fragment回包需按nextOffset继续读取，拼接text恢复完整JSON。编辑摘要包含真实boxPt、画布及引用文字样式。新增StageReview记录与宿主幂等轮次，不把保存页图声称为独立视觉验收。

旧Codex0.89会丢失object/string联合类型。MCP的ppt_patch操作value明确按字符串传输：setText是字面文本，setBox/setStyle/updateData等是JSON对象字符串，例如`{"operations":[{"slideId":"P03","elementId":"headline","op":"setBox","value":"{\"w\":850}"}]}`。宿主解析后继续走原RevisionOperation；原有字典调用仍接受，未改写通用业务契约。

实际验证和未达成的成本目标见[本轮报告](../../workflow/template-adaptation-report.md)。

历史 1.15.3：新 Codex 任务固定 `contextContractVersion=2`，概览提供实际工作台 `workbench` 原生对象契约；完整上游参考按需读取。`period` 仅可使用所选行共同的真实源单元格值，月度序列应省略或设为 null。旧任务无版本字段时保留原参考及无损分页。真实测试诊断见[历史单页结论](../../workflow/evidence/current/README.md#已清理单页实验的历史结论2026-12-04)；此修复尚未进行新模型验证。
