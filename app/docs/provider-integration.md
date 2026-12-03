# 当前模型接入与官方文档核对

历史源码与已提交报告可查 [Git 历史](../../archive/HISTORY.md)；旧本地测试二进制已清理，本页历史路径不作为恢复或操作入口。

核对日期：2026-11-30。参考用户提供的 [Foryo API 文档](https://gpt168.app/docs)，通过浏览器读取 LLM 与图片分类。命令行直接读取该文档返回 403，但真实 API 调用与浏览器文档访问均成功，不能把文档页 403 归因于 API 密钥。

| 项目 | 文档与当前实现 |
| --- | --- |
| 对话接口 | 文档列出 `/v1/chat/completions` 和 `/v1/responses`；当前使用前者，Bearer 鉴权，JSON 决策由应用校验 |
| 输出上限 | 文档示例使用 `max_tokens`；当前发送 `max_completion_tokens`，已由实际 gpt-6.1-sol 制作与续接验证。该字段对其他模型的兼容性需分别验证 |
| 生图接口 | 当前使用 `/v1/images/generations`，发送单张、尺寸与质量参数，返回 PNG Base64；与文档同步接口方向相符 |
| 返回形式 | 文档提供可选 `response_format`；当前省略该参数，实际模型返回 b64_json。适配器只消费 Base64，未启用 URL 下载或参考图编辑 |
| 模型与画质 | 文档示例不等于令牌权限清单。当前两个模型来自实际 `/v1/models` 查询；本轮只验证 1024×1024 与 low，未扩展其他模型的画质档位 |
| 暂时性错误 | 文档允许限流和上游错误稍后重试；当前保存服务等待时间，支持手动继续，结果未知请求不重发 |

相关依据：[LLM 参数](https://gpt168.app/docs#llm-params)、[错误处理](https://gpt168.app/docs#llm-errors)、[图片参数](https://gpt168.app/docs#image-params)。以上是接口方向核对，实际边界以 真实制作记录（归档原路径：`experiments/agent-live-models-20261130/README.md`）和 原任务恢复记录（归档原路径：`experiments/agent-recovery-20261130/README.md`）为准。

主模型已完成真实 Skill 决策、初稿、局部修改、编译与 PDF 原任务续接；独立生图完成一张真实图片及单页放置。密钥只在服务内存或指定环境变量中使用，不进入项目、配置和日志；服务重启后网页凭据需重新填写。

当前 JSON mode 使用遵循 [JSON 输出规范](https://developers.openai.com/api/docs/guides/structured-outputs)：主 Agent 新任务明确要求输出 JSON。此前未添加该指令导致真实请求异常；同一网页配置补齐指令后已通过单因素对照及七轮真实业务，见 根因与修复（归档原路径：`experiments/provider-compatibility-20261130/README.md`）。没有为此更换模型、密钥或协议。

文档还介绍其他协议、图像理解与函数调用。这些能力需要对应令牌权限、模型实测与独立适配；当前 Agent 使用受校验的 JSON 决策和已注册业务工具，尚未宣称原生 function calling、严格 Schema、模型视觉或参考图编辑已实现。
