# 独立配图生成

`presentation@82` 的 `ppt-asset-create@1`（`production`）。仅负责授权生图和尺寸交接，既有照片与原件不经过本方法。

按目录用 `ppt_skill_help` 加载方法，再经 `ppt_invoke_skill` 调用 `ppt_generate_image`。`ppt_context` 可直接读取。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-asset-create-v1` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-asset-create`，修订 `1`。

工具声明：`["generate_image"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 针对已确认的视觉缺口生成单件插画，按实际尺寸和可见轮廓交接。 |
| [SKILL.md](SKILL.md) | 独立配图生成 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
