# 当前源码发行

版本来自 `app/pyproject.toml`。根目录执行 `python -B -X utf8 workflow/package-aippt.py`，生成 `aippt-workbench-<version>/` 下的 ZIP 和 manifest.json；随后 `workflow/check-release-package.py` 写入 package-check.json 并清除临时解压副本。

只保留当前发行，不积累旧 ZIP。文件不进入 Git，历史源码从 Git 查询。包内不含用户项目、私有模板、凭据、运行数据库或已安装依赖。
