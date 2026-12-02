> 历史与兼容接口记录。当前产品流程和范围以 [交付说明](../../交付说明.md) 及 [技术文档](../../AIPPT智能体技术实现文档.md) 为准。以下旧界面或人工审核步骤不作为当前使用要求。

旧证据已收入[本地恢复包](../../archive/README.md)；本页标注的归档原路径用于恢复，不是当前操作入口。

# 模型接口与可恢复任务执行

当前兼容服务的协议与参数核对见 [官方文档接入核对](provider-integration.md)，真实 Agent 制作与恢复见该页的证据链接。下文保留 WF10 的 CLI 流水线契约。

WF10 已完成文本提供方、模型输出契约和可恢复阶段执行。真实兼容接口 `gpt168.app` 的 `gpt-6.1-sol` 已完成六页规划、Office及浏览器验证；实际供应商回传用量与范围见阶段报告（归档原路径：`workflow/evidence/WF10-review.md`）。真实稿在 `experiments/wf10-real-model/`，本地故障夹具在 `experiments/wf10-pipeline-smoke/`；`work/`保留WF09比较基线。

提供方使用 Python 标准库 HTTP，不增加 SDK。`app/config/provider.example.json` 提供完整模板，复制为同目录 `provider.local.json`，填写模型名、请求地址和密钥环境变量名。配置只保存环境变量名，密钥来自运行进程的环境。新设的用户/系统环境变量需让运行进程重新继承；不要把密钥写进 JSON、参数或聊天。

兼容接口示例：

```json
{
  "protocol": "chat-completions",
  "endpoint": "https://YOUR_HOST/v1/chat/completions",
  "model": "YOUR_MODEL",
  "apiKeyEnv": "PPT_MODEL_API_KEY",
  "timeoutSeconds": 180,
  "maxOutputTokens": 12000,
  "maxAttempts": 2
}
```

当前非敏感配置已保存为 `app/config/provider.local.json`，使用 `chat-completions`、`https://gpt168.app/v1/chat/completions`、`gpt-6.1-sol`和 `PPT_MODEL_API_KEY`。密钥只在本轮调用进程中注入，后续新调用需本机设置环境变量。可在PowerShell使用 `Read-Host -AsSecureString`获取密钥，再通过 `System.Net.NetworkCredential`转换给进程环境；不要写进配置文件。完整规划实测耗时约101秒，当前超时设置180秒。

`endpoint` 是完整请求地址，不自动拼路径。支持 `responses` 与 `chat-completions` 两种报文形式；后者发送 `response_format: json_object` 和 `max_completion_tokens`。并非所有兼容服务支持这些字段，需按实际响应实测。外部服务使用 HTTPS；无认证的回环 HTTP 仅用于本地夹具。禁止自动跟随重定向，避免将认证头发送到其他位置。显式发送 `User-Agent: pptflow/0.1` 和JSON Accept；该服务默认Python请求头曾返回403，改后认证与规划实测成功。其他服务及此服务Responses端点仍需分别实测。

模型调用保留请求正文、原始响应、结构化输出、供应商用量和逐次耗时；不保存认证头。已知密钥若回显到错误或响应会被替换。仅明确的 408/429/500/502/503/504 HTTP 响应有限重试；超时不自动重复，避免在供应商可能已计费时重复提交。截断、拒绝、非法 JSON 或契约错误不自动改成成功，原始响应供检查。费用不按假设单价估算，供应商未返用量时保持空值。

单步接口：

本机新调用可在PowerShell中临时输入密钥，输入不回显；关闭该终端前清除进程变量：

```powershell
$pptCredential = Read-Host 'PPT_MODEL_API_KEY' -AsSecureString
$env:PPT_MODEL_API_KEY = [System.Net.NetworkCredential]::new('', $pptCredential).Password
# 执行下方model或run命令
# 完成后：Remove-Item Env:PPT_MODEL_API_KEY
```

```powershell
.\app\pptflow.ps1 model --project work --provider app/config/provider.local.json --task materials --instruction "按已有来源块整理主题与缺口"
.\app\pptflow.ps1 model --project work --provider app/config/provider.local.json --task plan --seed-plan work/planning-input.json --instruction "优化汇报顺序和讲稿，保留事实和限定"
.\app\pptflow.ps1 model --project work --provider app/config/provider.local.json --task revise --instruction "提出缩短总结页标题的对象级修改"
```

`materials` 返回 MaterialDigest，主题必须引用现有来源块。`plan` 需要已核验的 seed，返回完整 PlanningInput，执行 WF09 来源、计算、时间、材料和模板容量检查；已核实主张必须原样保留，不能新增自认证事实。`revise` 返回 RevisionPatch，核对当前修订与已有对象，WF11已接通 `revise --patch` 应用，字段与资源校验见[修订说明](revision.md)。三个命令均只保存候选至 `model-runs/`，不替换当前项目。语义真伪、科学合理性仍需来源审阅。

流水线使用 `app/config/pipeline.example.json`：路径相对该配置文件解析，`provider`、`seedPlan`、主题和模板及可选导入输入在新运行开始时复制冻结。不要把旧运行的冻结配置改成新的接口配置；更新配置后创建新运行。

```powershell
.\app\pptflow.ps1 run --project work --input app/config/pipeline.example.json
.\app\pptflow.ps1 run --project work --resume RUN_ID_FROM_RESULT
```

阶段顺序为 `ingest-* → model → plan → build → preview → render → audit`，`stopAfter` 可以提前停在指定阶段。`imports` 使用 `file/sourceId/origin`，可附 `selection/xparseJson/providerPdf`，沿用 WF08 导入规则；已有来源不要重复列入新运行。新输入通过单独 sourceId 登记，复用来源时直接留在项目规格中。

每个运行在 `work/runs/<runId>/` 保存冻结输入、原项目、模型上下文与 `run.json`，每阶段保存输入哈希、次数、时间、结果和产物哈希；模型请求还保存独立 API 尝试记录。恢复复用输入相同且哈希一致的已完成阶段，重新执行失败阶段。计划发布后恢复不会再次调用模型或增加修订；编译成功后 Office 失败不会重编译。外部修改项目、冻结输入或已完成产物会明确报错，保留当前可用稿；需从新项目状态建立新运行，或恢复原文件后续跑。

新模型输出先完整校验再发布，失败不覆盖项目。已有模型输出可单独人工修正后按 WF09 `plan --input` 运行；不应直接修改已有运行的哈希绑定产物。`project.json` 发生正常阶段发布后记录预期哈希；进程若恰在发布与运行记录落盘之间终止，需核对项目与修订并从当前状态新建运行，尚不提供跨文件事务恢复。

`audit` 保留既有视觉检查流程：自动检查成功后可返回 `needs_visual_review`，开发者检查实际导图并在构建目录保存绑定本稿的 `visual-review.json` 后，使用同一 run ID 恢复，复用导入、模型、规划、编译、预览和导图，仅更新审核。审核通过才推进 `manifest.currentBuild`；`lastRun` 记录最后运行。已完成运行也可恢复核对，不靠内存缓存。

`run` 返回 `failed/needs_visual_review` 时退出码为1；命令输入错误为2；达到指定阶段为0。阶段失败不代表来源文件已回滚：已成功的导入和计划修订保留，可用构建指针保持原稿。

真实模型与本地恢复接线见 阶段报告（归档原路径：`workflow/evidence/WF10-review.md`）。`workflow/run-wf10-local-smoke.py` 是显式本地模拟服务器加实际 Office 的一次性实验；结果可按隔离项目 run ID 继续验证，不能用于证明外部模型可用。WF10 当时未配置 image provider，使用已有图片和图表；当前网页 Agent 的独立生图配置与真实接入见 [生图说明](agent-images.md)。文档与JSON Schema定义提供方/流水线配置，图像生成不与文本接口混用。
