# 产品源码

产品版本以 [pyproject.toml](pyproject.toml) 为准，默认 `presentation@23`。在项目根目录使用 `setup-aippt.ps1` / `start-aippt.ps1`，不要在本目录另起一套配置。

当前产品 1.21.8 为宿主路径兼容补丁，默认 `presentation@23` 不变。四套退役 SVG 包、已发布资产与样本脚本采用镜像归档，旧任务 URL 维持；现行目录与归档边界见[历史入口](../archive/README.md)。正式 8080 六项 GET、48 个旧资源 HTTP 哈希比对及 Edge 浏览器核对通过，见[本版验收](../workflow/audit-resolution-1.21.md#acceptance-1-21-8)；1.21.7 已验证成果保持原归属。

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
