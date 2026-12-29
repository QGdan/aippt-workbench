# 产品源码

当前版本：1.22.66（未打包） · 默认工作流 `presentation@85` · [当前验收](../workflow/audit-resolution-1.22.md#acceptance-1-22-66)

版本以 [pyproject.toml](pyproject.toml) 为准。首次在项目根目录运行 `setup-aippt.ps1`，日常使用 `start-aippt.ps1`。

[工作流](agent-skills/workflows/presentation-v85.json)使用独立大纲角色（创建 `ppt-content-plan@4`、修订 `ppt-outline-dialog@3`，有资料才加 `ppt-material-intake@3`）、主管 `ppt-supervisor@2`、全稿指导 `ppt-deck-director@3`、选版 `ppt-resources@7`、章节蓝图 `ppt-brief-layout@1`、试排 `ppt-chapter-layout@2`、按页选择独立制作方法（指定原件也使用分离的蓝图与原版填充方法）、精修 `ppt-deck-editor@6` 和交付 `ppt-deliver@12`。新任务使用首稿风格合同 6，无模板新建任务使用上下文合同 4。旧任务沿用冻结方法。

提示、警告、免责声明、来源、署名、编号、溯源信息、审核与制作说明都放入对应页演讲者讲稿。两种写页工具均可用 `speakerNotesAppend` 追加新说明，保留原稿。

默认设计优先，按主证据和内容关系选版。[模板选择](web/templates.js)与[大纲编辑](web/outline.js)通过 `POST /api/template-match` 获取候选。[匹配模块](src/pptflow/template_match.py) 当前依据已保存大纲、关联素材和适配页预筛候选；研发目标是按场景/色调检索完整套系、冻结背景母版，再按页职责匹配同套原页或背景兼容模块，不能为版式自动改大纲。详见[双范式方案](../workflow/template-library-design.md)。制作前可逐页换版或选择独立 SVG，任务启动时重新校验并冻结选择。

[PPT 资源库](../workflow/resource-library.md)统一检索正式模板、替换页、专用组件 PPT 和模板标记页。按原序逐页去重，旧编号指向保留稿。除按需制作包外，三个预置原版包包括绿金完整原件 `green-gold-report@4`（第 4、7、12 页换字和换图）、绿金独立第 7 页（只换字）和蓝金扬帆（保留 8 个适配页）。[绿金声明](template-packs/green-gold-photo.json) 随源码维护，私有原件另存。详见[模板资源](docs/template-packs.md)。跨套限指定原生组件。视觉检索只读取已封存记录。1.22.2 已验证单张商品图标注。1.22.3 完成原生单页核对，真实整稿仍待验证。

Python 服务位于 `src/pptflow`，前端在 `web`，Node 原生编译在 `node`，Office 集成在 `scripts`。项目内 Skill 注册表在 `agent-skills`，固定上游在 `vendor`；产品版本、Skill 修订和上游提交各自独立。

配置以 `config/runtime.example.json` 为模板，本机覆盖写入忽略提交的 `runtime.local.json`。SVG 转换器位于 `vendor/svg2pptx`。密钥由网页设置保存在内存；测试脚本不得读取密钥文件。

按具体改动选择 `tests` 中相关检查。单页真实业务验证入口是 `workflow/check-codex-ppt-live.py`，使用工作台 API；默认仅预览，授权后使用合成输入与工作台内存连接，不替换模型。文档和目录检查使用根目录的 `workflow/check-project-consistency.py`。

[工作台操作](docs/workbench.md) · [技术实现](../AIPPT智能体技术实现文档.md) · [检查工具](docs/presentation-checks.md) · [原版适配](docs/original-template-adaptation.md)

<!-- directory-inventory -->

## 目录、版本与调用

工作台现行产品源码、资源入口与依赖声明；从根目录 start-aippt.ps1 启动。退役 SVG 资源的镜像归档不参与本目录正文索引维护。

产品版本统一读取 [pyproject.toml](pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [agent-skills/](agent-skills/README.md) | 子目录职责、文件与调用说明见入口。 |
| [config/](config/README.md) | 子目录职责、文件与调用说明见入口。 |
| [docs/](docs/README.md) | 子目录职责、文件与调用说明见入口。 |
| [examples/](examples/README.md) | 子目录职责、文件与调用说明见入口。 |
| [layouts/](layouts/README.md) | 子目录职责、文件与调用说明见入口。 |
| [node/](node/README.md) | 子目录职责、文件与调用说明见入口。 |
| [schemas/](schemas/README.md) | 子目录职责、文件与调用说明见入口。 |
| [scripts/](scripts/README.md) | 子目录职责、文件与调用说明见入口。 |
| [src/](src/README.md) | 子目录职责、文件与调用说明见入口。 |
| [template-packs/](template-packs/README.md) | 子目录职责、文件与调用说明见入口。 |
| [tests/](tests/README.md) | 子目录职责、文件与调用说明见入口。 |
| [themes/](themes/README.md) | 子目录职责、文件与调用说明见入口。 |
| [vendor/](vendor/README.md) | 子目录职责、文件与调用说明见入口。 |
| [web/](web/README.md) | 子目录职责、文件与调用说明见入口。 |
| [package-lock.json](package-lock.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [package.json](package.json) | Native PPTX compiler used by the Python CLI |
| [pptflow.ps1](pptflow.ps1) | PowerShell 启动或系统集成脚本。 |
| [pyproject.toml](pyproject.toml) | 包元数据与版本依赖声明。 |
| [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | 上游与依赖记录 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
