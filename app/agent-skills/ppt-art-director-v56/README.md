# 读图与按页取景

用全景交代位置，局部放大支持观察。把每页可见范围、证据与实际文字容量对应起来。 由 `presentation@75` 使用。`skill.json` 定义可调用工具，`SKILL.md` 分开记录已绑定上传照片和指定原版资源的处理方式，按任务路线冻结。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v56` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `56`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 用全景交代位置，局部放大支持观察。把每页可见范围、证据与实际文字容量对应起来。 |
| [SKILL.md](SKILL.md) | 读图与按页取景 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
