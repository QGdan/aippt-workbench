> 历史与兼容接口记录。当前产品流程和范围以 [交付说明](../../交付说明.md) 及 [技术文档](../../AIPPT智能体技术实现文档.md) 为准。以下旧界面或人工审核步骤不作为当前使用要求。

历史源码与已提交报告可查 [Git 历史](../../archive/HISTORY.md)；旧本地测试二进制已清理，本页历史路径不作为恢复或操作入口。

# Agent 按需导出 PDF 与 Office 检查 AG04b

日期：2026-11-30。任务现在可在同一 Agent / Skill 执行器中生成当前稿的实际 PDF 和逐页 PNG，复用已有编译、PowerPoint 脚本、桌面互斥及恢复机制。普通 PPTX 任务无需运行 Office。

## 网页操作

在任务页的「交付文件」选择「同时生成 PDF（需要 PowerPoint）」，或在目标中明确要求 PDF。默认模式可调用 render_office；Skill 模式使用当前「演示文稿制作与完善 · v5」中的 deck-export@1。历史任务的下一轮表单也可选择交付文件，默认仍为 PPTX 与网页预览。

工具先复用当前有效 PPTX 与预览，缺少时才准备构建；同版有效 Office 产物也可复用。完成后在执行详情下载本次 PDF，链接绑定具体构建和导出版本。修改或重新构建后，旧 PDF 保留在旧记录中；要求 PDF 的任务必须导出最终版本才能完成。

任务继续使用原来的暂停、取消与环境等待。PowerPoint 正被使用或另一个导图占用桌面执行槽时，进入 waiting_environment，保留当前文件和步骤；环境空闲后「继续任务」，无需重做整稿。不关闭用户 Office 会话，不按进程名批量结束进程。停止操作仍等待当前安全步骤收尾，不强杀进行中的 Office。

## 实际接口

GoalRequest 与 TaskFollowup 新增可选 `output: "pptx" | "pptx_pdf"`，默认 pptx。它表示最低交付要求，用户目标明确要求 PDF 时，驱动同样可以选择导出，不增加重复确认。

```json
{
  "goal": "精简首页，并交付同版 PPTX 与 PDF。",
  "mode": "improve",
  "output": "pptx_pdf",
  "workflowRef": "presentation@4"
}
```

仍使用 `POST /api/agent` 和已有 token / 请求 ID，后续轮次仍为原 followups 路由。`render_office` 无模型可填写的路径、构建 ID 或命令参数；宿主选择当前文稿构建。交付结果包含 buildId、officeReport、quality 及其当前性信息。轨迹中的导出动作同样包含具体导出引用。

PDF 与 PNG 使用 `GET /artifacts/<buildId>/deck.pdf?render=<renderId>` 或对应 slide-NNN.png。renderId 限定为单个已保存导出目录名，返回文件继续核对报告中的哈希；省略 render 时沿用原工作台最近导出接口。

AG04b 的 v3 任务使用 ExportDecision / ExportSkillDecision；v4 任务使用 ImageDecision / ImageSkillDecision 增加独立生图；当前 v5 使用 ConversationDecision / ConversationSkillDecision 增加此前记录读取。v1/v2/v3/v4 Schema、提示和冻结方法保留。工作台只展示当前 presentation@5，旧版本仍能明确引用和恢复；冻结旧方法的关联轮次不会自动获得导出 Skill，对应表单会禁用 PDF 选项并提示从任务主表单选择当前执行方式。

默认 pptx 的后续请求在计算幂等摘要时省略新增默认字段，继续兼容旧客户端已接受的 followup 请求。将同一请求 ID 的 output 改为 pptx_pdf 仍视为内容变化，不能冒充原请求重试。

## 导出检查与恢复

[agent/office.py](../src/pptflow/agent/office.py)组织准备构建、预览、Office 导出及结果检查，各步使用现有日志、控制边界与文件哈希。业务函数继续持有项目锁，导出步骤不改项目规格，执行前后还会检查项目 token；Office 期间发生外部人工改稿时保留新稿，旧任务进入 needs_reconcile。

[audit.inspect_office](../src/pptflow/audit/__init__.py)是无发布副作用的已有证据检查：核对冻结输入、源 PPTX、完成状态、清理状态、页数、每页 PNG、真实 PDF 头与产物哈希，并检查报告中已记录的 Office 文字边界。布局容量和原生包检查复用 AG04a。超出文字框的问题记录为 office_text_overflow，定位页面和对象，驱动可选择原修订工具处理后重新导出。

Office 已产生完整结果，但服务尚未登记构建或步骤时退出，`render-operations/<摘要>.json` 将该步骤关联到导出报告。恢复先验证同一 PPTX 和已完成产物，再补齐记录，避免重复启动 Office；失败或没有完成报告的操作不冒充成功。导出报告和全部交付文件进入步骤的哈希记录。

导出后若又修改或重建，完成判断不能用先前 PDF 代替新版本。已检查的当前构建有明确问题时，仍不能直接声称全部完成；可修复复检或请求必要补充。没有单独引入固定检查顺序、二次审批、第二个任务执行器或完整审计门槛。

## 验证与限制

[9 项导出定向测试](../tests/test_agent_office.py)覆盖最低交付要求、文件复用、登记前中断恢复、环境等待、修改后 PDF 失效、Office 文字问题定位、篡改证据、旧工具范围、幂等兼容及外部人工修改保护。相关测试和真实浏览器 / PowerPoint 记录见 本轮证据（归档原路径：`experiments/agent-office-20261130/README.md`）。

实际导出使用 Microsoft PowerPoint COM，需要可用的 Windows 桌面环境。本次真实验证生成了三页 PDF 与 PNG，没有调用外部模型；Office 编辑回查、视觉审核和自然语言事实独立核实未在本工具执行。文字边界只检查报告已记录的对象，不覆盖审美、所有 SVG 子对象或全部字体兼容性。正式 audit 继续沿用原条件，导出不会自动生成审核通过记录或推进 currentBuild。
