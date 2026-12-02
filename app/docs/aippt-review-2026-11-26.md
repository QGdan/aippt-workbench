# AIPPT 代码、接口与工作流检查

检查日期：2026-11-26。当前入口为本机 8080 端口。检查覆盖模型适配层、网页状态、规划器契约、局部修订、构建、预览、PowerPoint 导图和下载。

## 发现与修复

| 问题 | 复现与影响 | 当前处理 |
| --- | --- | --- |
| 模型请求连接被拒绝 | 旧启动环境的 HTTPS/HTTP 代理指向 127.0.0.1:9；同环境 Python 请求复现 WinError 10061。正常启动环境可到达供应商。 | 后台已从正常环境重启。请求层保留代理策略，区分代理拒绝、服务拒绝、DNS、TLS 和超时，并返回对应恢复提示。 |
| 保存配置被当作连接成功 | 旧 ready 标记仅表示具有模型名和密钥。 | 增加配置、未测试、测试中、成功和失败状态。「保存并测试」真实请求模型并检查 JSON 响应。 |
| 接口与网关错误难辨认 | 未带凭据的端点探测分别遇到过 Cloudflare 403 和鉴权 401；原界面只有原始异常。 | 区分网关、密钥权限、端点、限流、服务错误和输出格式。测试失败后可在同一对话框修改或重试。 |
| 模型重复填写编译器字段 | 真实模型将 headline、label、footer、page 放进 slots，导致编排器拒绝。原先模拟响应没覆盖这种情况。 | 提示词声明字段归属，布局上下文补充 contentSlots。规范化只移除与页面字段完全一致的重复项；冲突内容仍拒绝。保留原始输出供追溯。 |
| 手动编辑后需要额外构建 | 与 AI 应用修改后的行为不同，预览和下载不够连贯。 | 手动修改成功后也自动生成 PPTX 与浏览器预览。失败时显示重建入口。 |
| 换选区后仍显示旧建议 | 页面和修订没变，但用户编辑目标已改变。 | 前端按建议 ID 记录请求选区；换区域或换页即隐藏旧建议。服务端继续校验建议基准修订。 |
| 连接并发状态可能串用 | 旧请求返回时连接配置可能已经更换。 | 使用连接快照和锁，旧请求不覆盖新密钥对应的结果。 |
| 重复 DOM ID | 预览脚注的 preview-note/build-id 各重复一次。 | 移除重复节点，六种尺寸检查确认 ID 唯一。 |

## 本次证据

- [连接层测试](../../experiments/aippt-connection-final/connection-tests.log)：9 项通过，含两种实际 HTTP 协议、模型错误恢复、代理信息不泄漏、连接并发、规范化和实际规划器集成。
- [模型执行器测试](../../experiments/aippt-connection-final/provider-pipeline-tests.log)：5 项通过，含重试、密钥脱敏、不完整响应和构建断点恢复。
- [网页全流程](../../experiments/aippt-connection-final/browser-flow/result.json)：创建项目、导入 CSV、连接失败后恢复、生成三页、越界拒绝、选区改字、切换选区隐藏建议、空白新增文字，以及 PowerPoint/PDF 下载。模型响应来自本机测试服务。
- [六页手动流程](../../archive/maintenance-2026-11-28/experiments/aippt-manual-final/browser-check.json)：修改后自动重建，非目标五页规格不变，旧版本写入被拒绝，Office 读回修改文字，文件下载哈希对应构建清单。
- [真实模型](../../experiments/aippt-connection-final/live-result.json)：用户在网页配置的 gpt-6.1-sol 参与两次业务请求。首次规划输出因重复字段失败；规范化同一份真实响应后，编排与构建恢复，真实局部改字、建议应用、PowerPoint/PDF 导出和原生文字读回通过。未为恢复整稿额外调用模型。
- [布局检查](../../experiments/aippt-connection-final/layout-review.json)：1440、1024、820、768、390、320 像素宽度无页面横向溢出、无重复 ID，导出菜单可见，减少动态效果生效。未出现浏览器脚本异常。

真实项目保存在网页项目列表，名称为「AIPPT 工作台流程演示」。[真实 PPTX](../../experiments/aippt-connection-final/live-deck.pptx) · [真实 PDF](../../experiments/aippt-connection-final/live-deck.pdf) · [实际工作台](../../experiments/aippt-connection-final/live-workbench.png)

## Taste 界面调整

保留直接工作的编辑器结构。左侧展示真实 PowerPoint 缩略图；中央画布显示当前页，顶部显示资料数量、页数及当前修订状态；右侧提供区域选择、自然语言指令、快捷指令、建议和手动对象编辑。大屏三栏独立滚动，平板先展示整幅画布，手机提供独立切页控件。

工作台采用白色操作面、低饱和灰色背景和单一蓝色操作色。错误提示靠近画布并带可执行的恢复入口。模型对话框展示实际测试结果与响应耗时，保存配置不显示成验证成功。保留焦点轮廓、Escape 关闭菜单及减少动态效果设置。

## 当前边界与复现

真实模型本次验证的是两页无来源的概念稿，并未替代科研事实核验、复杂模板和长稿视觉审查。图像分割、任意 PPTX 的工作台导入、跨主题模板选择和 WPS 实际导图仍按实现文档记录为后续能力。

启动方式见 [操作指南](workbench.md)。本轮浏览器脚本为 [run-aippt-web.cjs](../../archive/frontend-before-modules-20261129/workflow/run-aippt-web.cjs)、[run-wf14.cjs](../../archive/frontend-before-modules-20261129/workflow/run-wf14.cjs)。针对已配置的本机工作台，可以使用 [真实链路复现脚本](../../workflow/run-aippt-live-review.py)，需设置 PYTHONPATH 为 app/src；会新建独立项目并实际调用模型。密钥从运行中的工作台使用，不从脚本读取或落盘。
