# 当前开发与交付入口

启动、业务流程和限制见[项目入口](../README.md)及[技术实现](../AIPPT智能体技术实现文档.md)。默认工作流为presentation@14，任务状态记录在[development-workflow.json](development-workflow.json)。

| 入口 | 用途 |
| --- | --- |
| `package-aippt.py` | 按项目版本生成干净源码包与逐文件哈希，不复制用户文稿或运行数据 |
| `check-release-package.py` | 解压源码包，核对文档链接、编译、启动和模板资源，复用本机依赖 |
| `build-design-library.py` | 构建设计样稿 |
| `build-template-library.py` | 构建模板库；`--refresh-previews`通过PowerPoint刷新真实页图 |
| `build-template-packs.py` | 整理模板包清单与原型 |
| `check-template-library-browser.cjs` | 浏览器验证模板浏览与选择 |
| `check-template-studio-live.cjs`、`check-themed-studio-live.cjs` | 通过网页模型连接验证原生制作、主题与指定页精修 |
| `collect-template-studio.py`、`collect-themed-studio.py` | 收集对应真实任务的实际文件验收摘要 |
| `check-desktop-save.ps1` | 检查桌面保存往返 |

根目录执行：

```powershell
python -B -X utf8 workflow/package-aippt.py
python -B -X utf8 workflow/check-release-package.py
```

真实模型脚本使用正在运行的网页工作台API与内存中的连接，不读取凭据或替换模型。`check-*-live.cjs`会实际调用模型并写入本地`experiments/`；重复执行前先检查目标目录及已有任务。常规清理无需重新生成PPT。

[当前验收摘要](evidence/current/)随源码保存；完整文稿、页图和请求记录仅保留本机。旧脚本及技术路线产物已进入[本地恢复包](../archive/README.md)。

当前记录页定向核对：`check-records-browser.cjs`使用真实历史任务；`check-records-chain-live.py`使用网页内存连接验证SVG制作及恢复。原始资料和完整运行日志不进入源码包，操作入口见[生成记录说明](../app/docs/generation-records.md)。

交接维护入口：[技术交接报告](../技术交接报告.md)。1.10.1同步状态清单并把报告纳入干净源码发行，功能验证沿用1.10.0证据，发行解压检查单独记录。

1.11.0开始实现的设计蓝图、冻结原文与上下文优化见[实现说明](../app/docs/studio-context.md)。`check-studio-optimization-live.py --phase before|after`通过正在运行的工作台连接建立独立对照，固定同一份大纲；`collect-studio-optimization.py`只读收集实际Office图、PPTX/PDF、模型收据和耗时。原始资料和完整journal留在本机experiments，不读模型凭据，不用本地夹具代替业务模型。

稳定前缀及原生工具传输见[缓存对照报告](prefix-cache-report.md)。`check-prefix-cache-live.py`通过工作台内存连接执行四组小规模交错对照，原始usage与缺失字段分别保留；`check-prefix-business-live.py`另行验证一次指定页改稿和实际Office交付，不混入诊断指标。默认复用本机journal，新测试请换目录并提供存在的项目/任务。

1.11.1交付收据及问题分类的真实验证见[减少无效返修](studio-delivery-report.md)，复用上述指定页脚本并提供`--expect-delivery-evidence`。缓存问题保留，重点转回PPT实际制作；本地Codex驱动暂作后备，未切换。

1.11.2的[八页业务演示](business-demo-report.md)含原生图表、复杂关系图、原生预算表和真实模型配图。检查使用统一的[CLI/工作台工具](../app/docs/presentation-checks.md)，案例脚本只保留材料断言、采集和已知修正，不自动追加最后一轮模型审核。

1.12.0接入[Codex与PPT MCP](../app/docs/codex-driver.md)，真实制作入口`check-codex-ppt-live.py`，对照收集`collect-codex-ppt.py`；两者复用既有收集/编辑测试和共用检查服务。结果与开销限制见[本轮报告](codex-ppt-report.md)。

1.12.1项目审核与调度可视化见[审核报告](project-audit-20261203.md)；`check-execution-records-browser.cjs`复用真实Codex/旧驱动记录检查工具服务、前后页图和模板兼容，不调用模型。

1.13.0分阶段审核与分页上下文实测见[报告](codex-context-report.md)。`check-codex-ppt-live.py --directory <独立案例目录> --phase create|refine|repair`复用同案例输入；`collect-codex-ppt.py --directory <对照目录> --baseline-directory <基线目录> --baseline-driver codex --evidence-id <记录ID>`汇总实际历史。`check-svg-marker-normalization.cjs`对实际SVG转换前后做像素核对，不调用模型。

1.14.0单套原版蓝金适配与设计门禁审核见[记录](template-adaptation-report.md)。复用`check-codex-ppt-live.py --template blue-gold-sail --goal-file <要求文件>`；同一原版清单的发布和保持性检查见[实现](../app/docs/original-template-adaptation.md)。全库标注继续暂停。
