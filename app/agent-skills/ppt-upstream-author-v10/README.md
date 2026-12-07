# ppt-upstream-author-v10

供 `presentation@23` 的制作阶段调用。继承 @9 的蓝图、素材与路线写入方法，落实色调角色、原版继承和 Office 可编辑性；配合已有交付/精修工具核对实际页图，不新增制作权限。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-upstream-author-v10` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-upstream-author`，修订 `10`。

工具声明：`["create_deck", "generate_image", "read_slide", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 继承路线制作与只读契约，将色调角色落实为可编辑对象，并按实际 Office 页图核对可读性。 |
| [SKILL.md](SKILL.md) | 按路线制作 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
