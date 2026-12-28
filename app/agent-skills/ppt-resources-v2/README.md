# 按内容选页与核对标记素材

由 `presentation@69` 在设计阶段载入。套系选择见 [quark_runtime.py](../../src/pptflow/quark_runtime.py)，单次取件与引用记录见 [library_tools.py](../../src/pptflow/agent/library_tools.py)。原版预览是选页依据，素材引用不授予写入权限。旧作沿用各自的冻结版本。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-resources-v2` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-resources`，修订 `2`。

工具声明：`["read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 区分指定套系与锁定单页。按大纲查本地替换页和素材，沿用核验过的原生对象，记录页码与选用理由。 |
| [SKILL.md](SKILL.md) | 按大纲内容选择原页 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
