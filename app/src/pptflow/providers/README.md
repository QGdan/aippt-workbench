# providers

<!-- directory-inventory -->

## 目录、版本与调用

主模型与生图协议适配、流式输出及用量记录；连接来自工作台内存配置。

产品版本统一读取 [pyproject.toml](../../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [__init__.py](__init__.py) | Small HTTP model adapter; credentials stay in environment variables. |
| [cache_probe.py](cache_probe.py) | Bounded prefix-layout diagnostics via the workbench's own model session. |
| [diagnostics.py](diagnostics.py) | One-factor request diagnostics using a saved task and the current model session. |
| [images.py](images.py) | Single-image base64 transport with saved response reuse and no ambiguous resend. |
| [prompts.py](prompts.py) | Stable message boundaries for schemas/methods, deck data and changing inputs. |
| [streaming.py](streaming.py) | SSE decoding and durable partial text; a partial stream is never a completed result. |
| [tasks.py](tasks.py) | Model contracts reuse existing planning and revision structures. |
| [text.py](text.py) | 实现：ProviderConfig、NoRedirect、ProviderFailure、ProviderOutcomeUnknown、http_failure、transport_failure |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
