# ppt-motion-narration

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-motion-narration` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-motion-narration`，修订 `1`。

工具声明：`["render_office"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [provenance.json](provenance.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [skill.json](skill.json) | 动画、旁白和视频是可选扩展，不影响默认PPT制作。先确定是否有具体表达需求，再准备时间线、讲稿、声音和输出约定。当前平台尚未接入完整动画、TTS与视频执行器，仅保留方法指导，不把参考方法当成已支持工具。 |
| [SKILL.md](SKILL.md) | 动画与旁白扩展方法 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
