# planning

`outline_agent.py` 是创建和修订大纲的独立结构化角色：工单声明来源、方法和版本，返回完整 `OutlineResponse`；`draft.py` 校验并保存，大纲手动保存跳过模型。

<!-- directory-inventory -->

## 目录、版本与调用

资料读取、来源定位、对话大纲与整稿规划，由工作台策划 API 调用。

产品版本统一读取 [pyproject.toml](../../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [__init__.py](__init__.py) | Evidence-backed planning before deterministic layout compilation. |
| [design.py](design.py) | A saved, model-authored visual direction before individual page authoring. |
| [draft.py](draft.py) | Versioned content outlines and chat, separate from PPT publication. |
| [draft_models.py](draft_models.py) | Content outline contracts, independent of layout compilation and chat transport. |
| [evidence.py](evidence.py) | Resolve explicit claim bindings, bounded arithmetic, and competing factual values. |
| [footnotes.py](footnotes.py) | Remove duplicated status labels without shortening factual limitations. |
| [materials.py](materials.py) | Bounded source reading with explicit coverage and reusable chunk receipts. |
| [models.py](models.py) | Planning inputs keep narrative intent and material tasks beside actual page content. |
| [outline_agent.py](outline_agent.py) | Independent planning role: receives a typed order, not the production agent's context. |
| [pages.py](pages.py) | Small, independently cached page plans from the saved content outline. |
| [service.py](service.py) | Validate a human/model-authored plan and hand actual evidence to the existing composer. |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
