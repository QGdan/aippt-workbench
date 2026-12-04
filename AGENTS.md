# Project instructions

## Skills

- Do not invoke Superpowers skills automatically. Invoke using-superpowers, brainstorming, systematic-debugging or another Superpowers skill only when the user explicitly requests Superpowers or names that exact skill. This preference overrides automatic-trigger language in those skills.

## Development roles

- 项目审核、优化方向和方案由 **gpt-6.1-sol** 负责；实现、脚本执行和验证由 **gpt-6.1-terra** 负责。由宿主或任务发起方选择实际模型；不可仅凭提示词宣称已切换模型。
- 这是项目开发分工，与工作台用于制作 PPT 的主模型/生图连接分开。不自动改动工作台模型，不为简单改动额外启动审核智能体或审批轮次。

## Delivery and consistency

- Prioritize a working deliverable. Avoid speculative defensive gates, fixed test quotas, repeated approvals and redundant tests. Verify in proportion to concrete changes and risks.
- 每个逻辑改动完成后，核对代码、脚本、配置、文档、启动命令与产物的版本和路径一致性。产品版本以 `app/pyproject.toml` 为准，相关 Python/npm/锁文件/交付状态同步修改；纯说明修改不强制发新版。
- 运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除、移动文件后先运行同一脚本的 `--sync-readmes` 更新目录索引，再补充职责说明。该检查维护一致性，不代替与实际风险相称的功能验证。
- `presentation@14` 等工作流与 Skill 修订独立于产品版本；行为改变发布新修订并同步调用引用，保留历史冻结方法，不能原地覆盖旧任务的方法。
- 自维护源码目录均有 README.md，介绍直接文件、功能/工具调用和版本来源。第三方锁定源码、依赖、Git 元数据及生成任务内部不逐层生成 README，由入口说明边界。保留手写说明，只更新脚本维护的索引块。
- 清理已替代的研究、测试产物与缓存，不再复制成大体积 archive 压缩包。保留真实问题台账、必要输入、当前交付和用户资料；递归删除前核实绝对路径在工作区内。历史源码通过 Git 恢复。
- 首稿质量优先。重复返修问题反馈到设计/制作 Skill、工具和模板能力；确定性检查复用已有工具，模型集中判断实际视觉、关系与叙事，不以循环精修掩盖首稿问题。

## Main workbench acceptance

- **8080 是统一交付与验收入口**（`http://127.0.0.1:8080/`）。8081 等端口仅作临时开发验证；不得只在临时端口验证后宣称主工作台已完成或已生效。
- 涉及后端、启动配置、工作流或 Skill 注册的修改，交付前核对 8080 进程、实际项目、启动源码与当前文件；需要重启时按已授权范围重启 8080，再从 8080 验证对应 API 和界面。用户已要求同步到主工作台时不重复索要重启确认；说明内存模型连接是否受影响，不读取密钥文件。
- 使用 `python -B -X utf8 workflow/check-main-workbench.py` 核对 8080 的运行身份、版本、源码指纹、路线、Skill、模板和已有任务读取；按本轮改动从 8080 做相称的浏览器核对。脚本及文档默认使用 8080；临时端口结果必须明确标为预览，不能代替主工作台验收。
- 历史任务的冻结方法、旧 PPT 和产物不因源码更新自动改写。区分“当前运行实现已更新”“历史证据可读取”和“真实模型业务验证完成”，不得把三者混称为已验证；仍遵守单页、零模型优先和不自动重试的约束。

## Model testing

- 研发验证默认最多一页，先做本地、确定性的零模型检查；不再自动运行整稿压测、多页对照或批量返修。扩大范围必须有用户新的明确授权。
- 真实模型验证只执行当前用户授权的最小问题；先说明调用范围；用户未设置人工预算时不施加请求数、行动轮数或累计活跃时间上限。保留取消、真实错误和未知结果防重复发送，不自动重试或续跑。验证脚本默认预览，只有授权执行时才传入 `--run`。不要为了得到“通过”而循环烧额度。
- Use the models configured in the running web workbench for real business-flow validation. Test scripts use the workbench API and its in-memory connection, without reading credentials or substituting a local model fixture.
- Local fixtures are for targeted fault injection or reusable business inputs; distinguish them from real-model verification. No extra real-model calls are required for documentation or file cleanup alone.
