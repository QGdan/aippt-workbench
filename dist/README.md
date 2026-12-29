# 当前源码发行

产品版本读取 [app/pyproject.toml](../app/pyproject.toml)，默认方法和验收状态读取 [交付状态](../workflow/development-workflow.json)。当前提供源码，未打包。唯一启动入口见[根说明](../README.md)。

经授权打包时从根目录使用 `python -B -X utf8 workflow/package-aippt.py`，再由 `workflow/check-release-package.py` 写入验包收据。发行包不含用户项目、私有模板、凭据、运行数据库或已安装依赖。旧版 1.21.0 的本地 ZIP 和收据已清理，不再提供另一个可启动副本。
