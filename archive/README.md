# 历史与恢复

当前运行入口是[项目README](../README.md)。不再复制整套项目保存旧版本。

- 源码发行版本v1.0.0至v1.7.0已重建为Git提交与标签，详见[源码历史](HISTORY.md)。这些是发行包快照，不是原始开发提交。
- 2026-12-02清理的旧实验、旧发行包、早期技术路线和旧工作流证据保存在本地`local-artifacts-20261202.bundle`。它未上传GitHub，也不进入当前源码包。
- 本地`cleanup-20261202.json`记录备份SHA256、清理范围与结果。恢复包包含29,307个原文件，省略可重装依赖及Python缓存。创建后已核对Git完整性和全部文件对象。
- 当前文稿、上传资料、运行数据库及最近一轮实验文件保留原位；它们不属于源码仓库。

如需找回旧文件，在项目根目录恢复到独立目录：

```powershell
git clone --branch archive .\archive\local-artifacts-20261202.bundle .\tmp\legacy-restore
```

恢复目录内的`_RECOVERY_MANIFEST.json`记录原路径、字节数、SHA256和修改时间。按需复制指定文件，避免覆盖当前项目。恢复包SHA256：`e08a87acd78000a32380984c094a75e0862f3da5818eae7ecad894b463c77412`。

恢复包可能包含旧模型请求、材料与文稿，只在本机保存；跨设备保留这些资料时，单独备份该文件和当前用户项目目录。GitHub源码仓库不能替代用户资料备份。

v1.8.0已发布的Git标签保持不变；其本机源码ZIP及校验文件归档在`archive/workbench-1.8.0-20261202/`，当前发行输出以dist/README.md为准。

v1.8.2源码ZIP及其校验记录归档在`archive/workbench-1.8.2-20261202/`；Git标签保持不变，当前本地候选为1.11.0，入口见[发行说明](../dist/README.md)。

1.9.0绿金重构方案被用户否决，其私有包、旧脚本、对应测试和源码ZIP在本机`archive/rejected-green-gold-1.9.0-20261202/`保留。v1.9.0标签不改写；1.9.1引入的原版PPTX文字对象填充路径继续保留，当前1.11.1同时支持SVG设计重构，能力及验证边界见[技术交接报告](../技术交接报告.md)。

1.10.0恢复允许有目的的SVG设计重构，并优化生成记录。1.9.1发行ZIP在`archive/workbench-1.9.1-20261202/`保留；清理了7份可从版本ZIP重建的临时解压副本（384,830,338字节），没有删除用户文稿、私有模板或原始模型记录。

1.10.1补齐技术交接与状态一致性；1.10.0原始ZIP及其校验文件保留在`archive/workbench-1.10.0-20261202/`，对应Git标签不变。

文档校准前的1.10.1源码ZIP及校验文件保留在本机`archive/workbench-1.10.1-before-doc-sync-20261202/`；校准后的1.10.1输出归档在`archive/workbench-1.10.1-20261203/`。当前1.12.1本地候选输出以dist/README.md为准，ZIP哈希以相邻manifest.json及package-check.json为准；Git标签未改写。

稳定前缀优化前的1.11.0候选ZIP及校验记录归档在本机`archive/workbench-1.11.0-before-prefix-20261203/`，保留前一轮交付状态；当前候选以dist/README.md及对应manifest.json为准。

1.11.0稳定前缀版本的源码ZIP及对应检查归档在本机`archive/workbench-1.11.0-20261203/`。当前1.13.0输出以dist/README.md及对应manifest.json为准，旧Git提交和原始实验记录保留。

1.12.0源码ZIP及校验文件归档在本机`archive/workbench-1.12.0-before-execution-trace-20261203/`，当前1.12.1发行入口见dist/README.md；旧业务产物和Git历史保留。

1.12.1源码ZIP和校验记录保存在本机`archive/workbench-1.12.1-before-stage-reviews-20261203/`，当前1.13.0输出以dist/README.md为准。两套真实对照按独立experiments目录及audit-rounds保存，不覆盖原任务或失败历史。

1.14.0之前的1.13.0源码发行包保存在本机`archive/workbench-1.13.0-before-template-adaptation-20261203/`，当前发行入口为`dist/aippt-workbench-1.14.0/`。旧业务页图保留作真实对照，不混充本轮首稿。
