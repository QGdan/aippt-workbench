# Git 历史恢复

清理前版本：`f3d09197bbee115d60bf331b534077fd651af4fe`（1.14.0）。旧技术报告和已提交测试摘要可用 `git show <commit>:<path>` 查看，或在独立检出目录恢复；不要覆盖当前工作区。

版本和提交历史：`git log --oneline` / `git tag`。本轮未改写 Git 历史；旧二进制测试输出和本地恢复包已删除，不属于 Git 备份。

## 现有发行成品归档（2026-12-05）

原 `dist/aippt-workbench-1.21.0/` 已整目录移动至 `archive/releases/aippt-workbench-1.21.0/`，保留同一 ZIP、manifest、package-check 收据及原哈希；未重新打包。移动记录与哈希见[1.21.6 配套审计](../workflow/audit-resolution-1.21.md#follow-up-1-21-6)。这是现有本地成品的保留，不表示恢复此前已删除的测试输出。
