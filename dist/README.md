# 当前源码发行

当前版本：1.22.5（未打包） · 默认工作流 `presentation@25` · [当前验收](../workflow/audit-resolution-1.22.md#acceptance-1-22-5)

版本来自 [app/pyproject.toml](../app/pyproject.toml)。当前仅提供源码。单图标注与原生单页验证均有独立记录，尚未进行本版真实整稿验收。获授权后从根目录运行 `python -B -X utf8 workflow/package-aippt.py`，生成 `aippt-workbench-<version>/` 下的 ZIP 与 manifest，再由 `workflow/check-release-package.py` 写入验包收据；此处仅说明操作。

原唯一历史发行 `aippt-workbench-1.21.0/` 已原目录移动至 `archive/releases/aippt-workbench-1.21.0/`，ZIP、manifest 和收据的大小/SHA256 全部保持。历史包及验收范围见[历史入口](../archive/README.md)与[归档核对](../workflow/audit-resolution-1.21.md#follow-up-1-21-6)；不是当前交付包。

[绿金适配声明](../app/template-packs/green-gold-photo.json) 随源码维护，使用时需要对应的私有原件。发行包不含用户项目、私有模板、凭据、运行数据库或已安装依赖。历史成品是本地存档，源码历史从 Git 查询，不复制旧 ZIP 作为新发行。
