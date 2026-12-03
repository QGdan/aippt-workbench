# current

<!-- directory-inventory -->

## 目录、版本与调用

`workflow/evidence/current` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [template-adaptation-20261203/](template-adaptation-20261203/README.md) | 子目录职责、文件与调用说明见入口。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
