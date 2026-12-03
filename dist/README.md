# 当前源码发行包

当前本地候选版本1.13.0。根目录执行：

```powershell
python -B -X utf8 workflow/package-aippt.py
python -B -X utf8 workflow/check-release-package.py
```

输出到`dist/aippt-workbench-1.13.0/`：源码ZIP、`manifest.json`逐文件哈希和`package-check.json`解压检查结果。包中提供干净的起始文稿，不复制用户文稿、密钥、数据库、依赖或本地恢复包。

发行输出不提交源码仓库。旧发行包已纳入本地恢复包，旧源码可从[版本标签](../archive/HISTORY.md)获取。新电脑运行`setup-aippt.ps1`安装依赖，然后运行`start-aippt.ps1`。详见[交付说明](../交付说明.md)。
