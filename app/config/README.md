# config

<!-- directory-inventory -->

## 目录、版本与调用

运行环境与服务配置模板。runtime.local.json 仅本机覆盖，不提交；SVG 路径相对配置文件解析。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [pipeline.example.json](pipeline.example.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [provider.example.json](provider.example.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [resource-terms.json](resource-terms.json) | 资源检索受控词的中文显示名称，不改变封存记录。 |
| [runtime.example.json](runtime.example.json) | 结构化配置、契约或数据；字段定义以文件为准。 |
| [svg-vendor.lock.json](svg-vendor.lock.json) | 结构化配置、契约或数据；字段定义以文件为准。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
