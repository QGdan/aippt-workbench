> 历史与兼容接口记录。当前产品流程和范围以 [交付说明](../../交付说明.md) 及 [技术文档](../../AIPPT智能体技术实现文档.md) 为准。以下旧界面或人工审核步骤不作为当前使用要求。

历史源码与已提交报告可查 [Git 历史](../../archive/HISTORY.md)；旧本地测试二进制已清理，本页历史路径不作为恢复或操作入口。

# 独立生图模型与单页插图 AG05a

日期：2026-11-30。已将生图设置接入 Agent 实际工具：按目标生成一张插图，在指定页新增独立图片，或替换已有图片。普通文字和数据任务无需调用生图服务。AG05a 使用本机图片接口夹具验证；AG05b 已通过用户提供的兼容服务，以 gpt-6.1-sol 驱动 presentation@4，调用 gpt-image-2.6 生成并放置真实插图，见 实际接入记录（归档原路径：`experiments/agent-live-models-20261130/README.md`）。

## 使用方式

先在「设置 → 生图模型」启用并填写模型、最终接口地址、尺寸、质量和独立密钥。保存只保存配置，不发出图片请求，也不表示真实服务已验证。主模型负责选择提示和位置，生图模型只接收本次图片提示与图像参数；两者不共用密钥。

任务目标可以写「保留标题和正文，在首页右下空白区域增加一张抽象插图，并更新 PPTX」。默认目标模式可使用生成工具；Skill 模式选择当前「演示文稿制作与完善 · v5」，按需要使用 deck-image@1。

执行详情可展开「查看本次插图」，历史图片在服务重启后仍可查看。图片作为独立对象进入 PPTX，可移动、缩放和替换；像素内部不会因此变成可编辑文字、图表或矢量图。生成后仍由驱动按目标选择编译、检查或 PDF 导出，不增加必经生图步骤。

## 工具契约

`generate_image` 接收实际 slideId、elementId、prompt 和可选 boxPt；不接受图片 URL、文件路径、模型密钥或任意代码。

```json
{
  "tool": "invoke_skill",
  "stageId": "visual",
  "skillRef": "deck-image@1",
  "action": {
    "tool": "generate_image",
    "slideId": "cover",
    "elementId": "illustration",
    "prompt": "用于说明协作的简洁装饰插图，不包含文字或数据。",
    "boxPt": {"x": 700, "y": 315, "w": 190, "h": 125}
  }
}
```

新增图片必须使用未占用对象 ID 和画布内的 boxPt（pt）；位置需根据实际页面选择，示例坐标不适用于所有页面。替换已有独立图片时省略 boxPt，保留原位置与 fit。不能用此工具覆盖文字、图表或 SVG。范围、坐标和对象约束在付费请求前校验。

v4 任务使用 ImageDecision / ImageSkillDecision；当前 v5 使用 ConversationDecision / ConversationSkillDecision 并增加历史读取。旧 v1/v2/v3/v4 Schema 和提示继续保留。当前目录为 presentation@5，visual 阶段仍为可选，原方法包未改写。关联修改仍沿用父任务冻结方法；旧工作流没有生图 Skill 时，需要从任务主表单选择当前执行方式。

## 接口与文件

用户提供的当前服务文档已核对，模型、字段差异与实际验证范围见 [接入核对](provider-integration.md)。

[providers/images.py](../src/pptflow/providers/images.py)发送同步 Images 请求：model、prompt、n=1、size、quality，读取单张 `data[0].b64_json`。接口依据为 [OpenAI Images API](https://developers.openai.com/api/reference/resources/images/methods/generate)；当前适配器不发送 response_format，不读取返回 URL，不支持流式输出、参考图编辑或 SVG。

支持可完整解码的 PNG、JPEG 和 WebP 位图，WebP 转为 PNG 以进入现有 PPTX 路径。响应上限 48 MiB，位图边长不超过 8192px、像素数不超过 3200 万。gpt168.app 的 gpt-image-2.6 已实测 size=1024x1024、quality=low，返回 PNG base64；其他模型、参数与输出效果仍需分别验证。

每次调用保留 `ai-runs/<runId>/turn-NN/image/` 下的请求、尝试状态、原始响应、图片和 output.json；usage 按提供方原样保存，不推断费用。请求与配置日志不保存认证头或密钥。密钥只在内存或指定环境变量中使用，图片设置的非敏感参数随任务冻结。

[agent/images.py](../src/pptflow/agent/images.py)复用已有纯修订校验，并通过现有 revise_project / commit_project 将新资产和单页修改一起发布。来源标为 AI generated，关联模型、请求记录和文件哈希；文字、数据台账及其他页面继续受原约束保护。编译再将图片冻结为构建资源，不增加第二套编译器。

`GET /api/agent/runs/<runId>/images/turn-NN` 只读取该项目已保存的图片候选，核对任务和步骤文件哈希。它不触发生图，不读取模型给出的任意路径。

## 恢复与配置边界

成功响应保存后中断，可从原响应恢复而不再次请求；发布后中断沿用原提交记录，不重复修订。结果未知、超时或不满足位图协议时，不自动重新发送生图请求。只有已记录的 401/403 可在补齐原配置密钥后明确继续；未知结果需检查记录，确需重新生成时建立新任务。

图片凭据错误进入 waiting_credentials，界面引导至生图设置，主模型连接不会被误标失败。变更生图模型、接口、尺寸或质量会与冻结任务不一致；恢复原配置后继续，或基于当前稿新建任务。提交时未启用模型的任务不会在中途偷偷切换到新配置，需要启用后提交新任务或下一轮。

生成期间若出现人工改稿，保留人工版本和本机图片候选，旧任务停止发布；当前不自动变基。暂停或取消沿用共用安全步骤边界，已进入请求先保存结果，再停止后续动作，不承诺撤销远端费用。

## 验证与未覆盖项

[9 项生图测试](../tests/test_agent_images.py)覆盖新增与替换图片、非目标页面与原生文字保持、付费前校验、独立凭据、响应与发布恢复、未知结果不重发、人工修改保护、旧工具范围和位图解码。相关测试与网页实际编译记录见 本轮证据（归档原路径：`experiments/agent-images-20261130/README.md`）。

AG05a 没有外部文本/生图调用或 Office 重复导图，夹具图片明确标注 LOCAL IMAGE FIXTURE。AG05b 另存真实服务图片、原始响应、PPTX 与网页截图；两轮记录分别保留。生成插图不充当科学数据图、实拍证据或引用；模型视觉理解、原生 function calling、严格结构输出、参考图编辑及其他提供方能力仍未在本阶段验证。
