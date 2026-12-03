# vendor

<!-- directory-inventory -->

## 目录、版本与调用

固定上游代码。ppt-master 与 svg2pptx 保留原许可证与目录，不批量改写其内部说明。锁文件分别在各上游入口及 app/config。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| `ppt-master/` | 外部依赖或锁定上游资源，沿用原说明及许可证；不生成内部索引。 |
| `svg2pptx/` | 外部依赖或锁定上游资源，沿用原说明及许可证；不生成内部索引。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
