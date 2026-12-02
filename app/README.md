# 安装与开发

当前入口以 [根 README](../README.md)、[技术实现](../AIPPT智能体技术实现文档.md)和 [交付说明](../交付说明.md)为准。

需要 Python 3.12+、Node、PowerShell 7、Microsoft YaHei、Edge；实际 PDF/页图需要 PowerPoint。在项目根执行 setup-aippt.ps1 安装，start-aippt.ps1 启动，打开 http://127.0.0.1:8080/。凭据在设置中保存到服务内存，服务重启后重新填写。

| 路径 | 内容 |
| --- | --- |
| web | 四区工作台、合并策划和桌面往返 |
| src/pptflow/agent | 替换驱动、方法、工具和执行记录 |
| src/pptflow/planning/draft* | 独立内容大纲和聊天 |
| src/pptflow/editor.py | 历史与兼容页面服务 |
| src/pptflow/native.py | python-pptx 基础 SDK |
| node/compiler、node/preview | 原生编译、网页预览 |
| agent-skills | 分阶段方法和上游出处 |
| schemas | 导出的接口契约 |

开发验证按改动选取：test_stage_delivery.py、test_office_bridge.py、test_revision.py；当前界面脚本为workflow/check-studio-ui.cjs，真实业务脚本为workflow/check-visual-studio-live.cjs；旧Office流程脚本已归档。真实模型脚本仅调用当前网页 API，不读取凭据。接口 Schema 用 app/pptflow.ps1 schemas 更新。

[操作说明](docs/workbench.md) · [方法接入](docs/lightweight-skills.md)。旧高级任务/问答 API 为历史兼容，不是当前产品操作流程。

1.1.0新增src/pptflow/office_bridge.py与web/desktop.js；旧网页手动编辑器已归档。当前原生修改往返与Skill展示见根交付说明。

1.2.0新增providers/streaming.py、planning/pages.py、agent/progress.py与web/progress.js；默认presentation@9及16个@2方法。按页生成与恢复检查见[生成恢复说明](docs/generation-recovery.md)。

当前1.4.0默认presentation@11。design_library.py、planning/design.py、agent/polish.py提供视觉方向、原生预设与自由编排、实际看图精修和返修；reviewSlides支持只精修所选页，诊断结合本次目标与匹配大纲。planning/footnotes.py合并等价页脚状态，保留限定。真实样页可在设置下载。方法剖析见[研究文档](docs/ppt-master-analysis.md)。
