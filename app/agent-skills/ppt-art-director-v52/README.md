# 先确定观众要看见什么

从课堂观察、演示或比较所必需的证据出发，给原页分配阅读次序、重点与可见动作。 `ppt-art-director@52` 为 `presentation@71` 指定模板制作方法。`skill.json` 声明工具范围，`SKILL.md` 提供本路线的制作指令。其他路线继承原有通用说明，在任务创建时冻结实际正文。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-art-director-v52` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-art-director`，修订 `52`。

工具声明：`["create_deck", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 从课堂观察、演示或比较所必需的证据出发，给原页分配阅读次序、重点与可见动作。 |
| [SKILL.md](SKILL.md) | 先确定观众要看见什么 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
