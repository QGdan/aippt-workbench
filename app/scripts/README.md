# scripts

`export-template-page.ps1` 由原生预览工具调用，单次只导出指定页，不会改写原件。

<!-- directory-inventory -->

## 目录、版本与调用

Office COM 导出、编辑回读及桌面集成；由 Python 工具调用，不连接业务模型。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [export-template-page.ps1](export-template-page.ps1) | PowerShell 启动或系统集成脚本。 |
| [render-office.ps1](render-office.ps1) | PowerShell 启动或系统集成脚本。 |
| [render-svg-office.ps1](render-svg-office.ps1) | PowerShell 启动或系统集成脚本。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
