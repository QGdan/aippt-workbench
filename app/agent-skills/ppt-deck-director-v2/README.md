# 全稿美术指导与原件约束

`presentation@79` 使用 `ppt-deck-director@2`。`skill.json` 登记版本，`SKILL.md` 规定在支持的原版中先读不可删除分组、编号和字级容量。通过结构化工作单输出全稿规范，不开放写页或发布工具。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-deck-director-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-deck-director`，修订 `2`。

工具声明：`["read_slide"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 先读固定结构、容量与允许操作，再决定整稿共同语言和章节变化。 |
| [SKILL.md](SKILL.md) | 以实际版式能力约束全稿指导 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
