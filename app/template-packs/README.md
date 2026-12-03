# template-packs

<!-- directory-inventory -->

## 目录、版本与调用

内置模板包，pack.json 管理独立修订、原型、主题、能力和资源路径。私有包另在 .aippt。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [business-review/](business-review/README.md) | 子目录职责、文件与调用说明见入口。 |
| [editorial-story/](editorial-story/README.md) | 子目录职责、文件与调用说明见入口。 |
| [product-proposal/](product-proposal/README.md) | 子目录职责、文件与调用说明见入口。 |
| [research-defense/](research-defense/README.md) | 子目录职责、文件与调用说明见入口。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
