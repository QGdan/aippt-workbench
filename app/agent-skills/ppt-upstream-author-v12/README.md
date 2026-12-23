# ppt-upstream-author@12

从 `ppt-upstream-author@11` 派生，供 `presentation@25` 使用。`skill.json` 沿用原工具权限，`SKILL.md` 说明如何按原页文字对象填文、按声明的图片槽配图，无选定原页时写独立 SVG。用 speakerNotesAppend 追加讲稿。

<!-- directory-inventory -->

## 目录、版本与调用

`app/agent-skills/ppt-upstream-author-v12` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

独立元数据：`skill.json`，标识 `ppt-upstream-author`，修订 `12`。

工具声明：`["create_deck", "generate_image", "read_slide", "read_materials"]`。

| 文件 / 目录 | 作用 |
| --- | --- |
| [skill.json](skill.json) | 按原页文字对象填文、按声明的图片槽配图，无选定原页时写独立 SVG。用 speakerNotesAppend 追加讲稿。 |
| [SKILL.md](SKILL.md) | 首稿按选定版式制作 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
