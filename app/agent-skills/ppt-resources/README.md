# ppt-resources

由 `presentation@68` 在整体设计阶段载入。通过 `ppt_context` 查标记与完整原页，通过 `ppt_prepare_resource` 核对素材对象或绑定选中原件。实现与逐页来源保存在 [library_tools.py](../../src/pptflow/agent/library_tools.py)，历史任务使用各自的冻结方法。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-resources` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-resources`，修订 `1`。

工具声明：`["read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 按内容检索整套模板、替换页、专用组件和模板标记元素。在设计前绑定一份原件，沿用当前任务的对象权限。 |
| [SKILL.md](SKILL.md) | 按大纲选模板和原页 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
