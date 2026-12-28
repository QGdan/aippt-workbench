# 按页找版式与跨套原件

把每一页要呈现的物象与标记、整页和可用原生对象逐一对应，只绑定已核对的原件。 `ppt-resources@4` 为 `presentation@71` 指定模板制作方法。`skill.json` 声明工具范围，`SKILL.md` 提供本路线的制作指令。其他路线继承原有通用说明，在任务创建时冻结实际正文。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-resources-v4` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-resources`，修订 `4`。

工具声明：`["read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 把每一页要呈现的物象与标记、整页和可用原生对象逐一对应，只绑定已核对的原件。 |
| [SKILL.md](SKILL.md) | 按页找版式与跨套原件 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
