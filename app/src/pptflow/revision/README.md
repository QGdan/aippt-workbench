# revision

<!-- directory-inventory -->

## 目录、版本与调用

限定改稿、候选与变更范围处理；复用对象映射和事务发布。

产品版本统一读取 [pyproject.toml](../../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [__init__.py](__init__.py) | Apply explicit object patches to a new project revision, retaining the reviewed build. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
