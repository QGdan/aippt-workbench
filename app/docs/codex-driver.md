# Codex驱动与PPT MCP

工作台增加`driver="codex"`，由本机Codex CLI负责决策、上下文和工具调度。PPT MCP直接调用现有制作内核，不调用自研Agent的`create_deck/revise_slide`决策循环。原有驱动以`driver="studio"`保留，历史请求没有driver字段时继续使用原驱动。

## 使用

在工作台“设置→主模型”选择“Codex · PPT工具”，仍使用下方保存的主模型和独立生图连接。先保存内容大纲，再生成PPT；原有任务按创建时的驱动继续，后续改稿轮次继承父任务驱动。CLI仍通过工作台API提交：

```powershell
python -m pptflow agent start --url http://127.0.0.1:8080/p/<项目ID>/ --request request.json --wait
```

`request.json`在原有任务参数中增加`"driver":"codex"`；完整制作使用`mode="create"`和当前`outlineRevision`，指定页改稿使用`mode="improve"`及`reviewSlides`。网页大纲制作与智能体精修入口共用驱动选择；框选快速修改仍使用既有建议服务。

本机需已安装Codex CLI和Node。本轮接入针对已安装的0.89.0验证，不修改用户全局Codex配置或自动升级。驱动为任务建立独立CODEX_HOME，通过本机临时接口使用工作台内存连接；上游密钥不写入CLI配置，不交给模型或MCP进程。Chat Completions连接使用该版本支持的chat协议；Responses连接使用responses协议，后者未在本轮真实提供方验证。升级Codex版本后需核对协议兼容。

## 最小MCP工具

| 工具 | 复用实现 |
| --- | --- |
| `ppt_context` | 当前项目、冻结大纲、原始资料块与源表、上游制作参考 |
| `ppt_map_data` | `CellMap/resolve_map`，模型选单元格，宿主读取真实值 |
| `ppt_save_design` | 既有整稿设计及逐页蓝图契约 |
| `ppt_write_page` | `AuthoredPage/NativeObject`、原生图表/表格物化、资源替换 |
| `ppt_generate_image` | 既有生图服务及工作台内存连接 |
| `ppt_patch` | 既有`RevisionOperation/revise_project`，校验指定页范围 |
| `ppt_publish` | 固定PPT-master原生导出、Office导入、编译、预览及实际导图 |
| `ppt_check` | 共用`check_presentation`；beforeBuildId可复用构建差异/实际页图比较，不调用模型 |
| `ppt_view` | 当前构建对应的实际PowerPoint PNG，校验导出证据后返回图像 |

MCP使用标准stdio JSON-RPC，由Codex启动`python -m pptflow mcp --url <本机任务会话地址>`。会话由工作台持有，临时令牌通过环境变量传入；工具绑定当前任务、项目和修改范围。它是工作台托管的MCP会话，尚未提供独立常驻、多用户远程服务。后续Claude Code可复用工具层与stdio适配，不需重写PPT内核。

工具schema由现有Pydantic契约生成，展开本地`$ref`和可选nullable包装，以适配旧版Codex CLI，否则其模型请求会把嵌套对象误传为字符串。运行时仍按原有契约严格校验。源码SVG只允许当前asset引用与内部片段，不接受外部URL或任意本地路径。

Chat Completions转发保留MCP文字回执，将tool消息中的图像移至随后user多模态消息，避免兼容接口忽略图像。原会话续跑使用`codex exec resume`，不重新创建会话或改写已有请求。指定页改稿上下文只发送目标页及引用的数据/图片、整稿标题摘要，不重复发送完整制作手册与范围外对象。

## 状态与检查

继续复用工作台任务、步骤、项目锁、版本冲突、取消/暂停和实际供应商用量记录。Codex原始事件与每次提供方请求/响应保留在任务`codex/`目录，MCP调用在任务记录展示。请求限制通过原有供应商用量入口执行；缓存字段缺失保持未知，不推算费用。

确定性检查直接用工具结果，实际视觉关系由Codex读取页图判断；没有固定整稿审核轮次或另一个审核Agent。完成稿必须有当前项目对应的PPTX/PDF；未解决的脚本错误保留attention。检查详情见[可复用工具](presentation-checks.md)。

当前MVP支持保存大纲后的自由原生制作和现有对象改稿，真实模型定向修改已验证原生标题；图表、表格、图片及关系图节点/组合的编辑保存由脚本副本实测。复杂关系图几何重构未做Codex定向验证。原版PPTX模板填字继续使用原有驱动；动画、WPS本体和Claude Code驱动不在本轮范围。中断后完成页面和图片保留，跨轮上下文复用仍需依据真实记录继续优化。

真实验证入口为`workflow/check-codex-ppt-live.py`，通过工作台API和内存连接运行，不读取密钥。复用之前八页案例的上传字节及冻结大纲，完整制作与定向改稿分开记录，不把本地故障注入测试计为真实模型验证。

1.12.1生成记录可查看保存的Codex设计、各阶段工具和实现服务，以及实际Office页图；改稿前版本需与冻结输入哈希一致。工具错误保存事件，后续模型请求保存operation；Codex决策请求仍单列。Office新收据区分实际导出与复用，历史记录不作追溯猜测。详见[流程审核](../../workflow/project-audit-20261203.md)。
