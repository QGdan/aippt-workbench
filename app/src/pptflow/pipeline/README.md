# pipeline

<!-- directory-inventory -->

## 目录、版本与调用

工作台任务和步骤持久化调度，模型与工具调用留有可恢复收据。

产品版本统一读取 [pyproject.toml](../../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [__init__.py](__init__.py) | Python 模块初始化或共享声明。 |
| [models.py](models.py) | 实现：ImportInput、PipelineInput |
| [service.py](service.py) | Persist stage receipts and resume successful local work without repeating model calls. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
