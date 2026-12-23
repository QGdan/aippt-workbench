# fixtures

<!-- directory-inventory -->

## 目录、版本与调用

可移植的合成业务输入；复用输入不等于使用假模型。

产品版本统一读取 [pyproject.toml](../../app/pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [appointments-demo/](appointments-demo/README.md) | 子目录职责、文件与调用说明见入口。 |
| [earth-photo/](earth-photo/README.md) | 子目录职责、文件与调用说明见入口。 |
| [svg-marker/](svg-marker/README.md) | 子目录职责、文件与调用说明见入口。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
