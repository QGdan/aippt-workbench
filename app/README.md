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

开发验证按改动选取：test_stage_delivery.py、test_office_bridge.py、test_revision.py；当前界面脚本为workflow/check-template-library-browser.cjs，真实业务脚本为workflow/check-themed-studio-live.cjs；旧Office流程脚本已归档。真实模型脚本仅调用当前网页 API，不读取凭据。接口 Schema 用 app/pptflow.ps1 schemas 更新。

[操作说明](docs/workbench.md) · [方法接入](docs/lightweight-skills.md)。旧高级任务/问答 API 为历史兼容，不是当前产品操作流程。

当前本地候选1.11.0，默认presentation@14，核心适配器为src/pptflow/agent/upstream_studio.py。app/vendor/ppt-master保存完整上游制作引擎、模板和许可；新任务使用结构化设计蓝图、冻结证据回查及按章节精简上下文，见[实现与验证](docs/studio-context.md)。旧编译器和冻结请求保留支持历史任务与对象修改。

1.6.1曾补充模板卡片、原生预览弹窗、整套总览及30张实际内页。build-template-library.py --refresh-previews可从当前模板PPTX刷新导图；这不是成套设计主题生成器。后续方向见docs/template-library-roadmap.md。

1.7成套模板资源位于template-packs，网页列表与后端读取pack.json，不为每套模板新增工具。presentation@14通过templateThemes启用主题制作；旧工作流和已冻结任务继续保留。详见docs/template-packs.md。

1.9增加本机私有模板制作包和外部索引的已适配入口。私有资源放在.aippt/template-packs，单独备份，不进入源码发行包。工具及边界见docs/template-packs.md。
