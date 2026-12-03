# appointments-demo

<!-- directory-inventory -->

## 目录、版本与调用

`workflow/fixtures/appointments-demo` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [case.json](case.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [延迟分类.csv](延迟分类.csv) | 合成业务数据。 |
| [青岚试点方案.txt](青岚试点方案.txt) | 文本输入或依赖列表。 |
| [预算计划.csv](预算计划.csv) | 合成业务数据。 |
| [预约履约.csv](预约履约.csv) | 合成业务数据。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
