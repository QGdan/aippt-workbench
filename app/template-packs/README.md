# template-packs

本目录是现行模板扩展入口；四个退役旧包移至 `archive/retired-svg-templates/` 下的原目录镜像，历史资源由宿主兼容读取，不再参与新任务选型或提供新制作入口。当前自动推荐仍根据大纲候选页预筛。研发目标是先按场景、受众和色调选完整套系，再在锁定底色/母版后按页职责复用原页或兼容模块；具体见[双范式方案](../../workflow/template-library-design.md)。`green-gold-photo.json` 用原件哈希绑定第 4、7、12 页的文字和照片框；归档边界见[历史入口](../../archive/README.md)。详见[模板说明](../docs/template-packs.md)。

<!-- directory-inventory -->

## 目录、版本与调用

现行模板扩展入口。四套退役 SVG 包移入 archive 的原路径镜像，旧任务由宿主兼容读取；私有包另在 .aippt。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [blue-gold-sail-foreground.json](blue-gold-sail-foreground.json) | 蓝金原件的可编辑前景角色与已核验原位图表槽。 |
| [green-gold-photo.json](green-gold-photo.json) | 绿金原版图文适配声明，按原件哈希绑定图框、标题和分组。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
