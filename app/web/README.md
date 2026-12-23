# web

`quark-gallery.js` 展示本机夸克目录、归档位置和可按需读取的预览图。

<!-- directory-inventory -->

## 目录、版本与调用

工作台前端；页面与 API 状态、生成记录、模板、改稿和桌面编辑协同。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [design-library/](design-library/README.md) | 子目录职责、文件与调用说明见入口。 |
| [template-library/](template-library/README.md) | 子目录职责、文件与调用说明见入口。 |
| [app.js](app.js) | 网页启动、公共状态与 API 调用。 |
| [desktop.js](desktop.js) | 桌面副本打开、同步保存和导入往返。 |
| [index.html](index.html) | 页面入口与结构。 |
| [outline.js](outline.js) | 资料沟通、逐页大纲与制作入口。 |
| [progress.js](progress.js) | 任务进度、暂停恢复和已保存页面展示。 |
| [quark-gallery.js](quark-gallery.js) | 浏览器界面与交互逻辑。 |
| [records.css](records.css) | 界面样式。 |
| [records.js](records.js) | 生成记录、阶段工具服务和实际页图对照。 |
| [style.css](style.css) | 界面样式。 |
| [template-index.js](template-index.js) | 浏览器界面与交互逻辑。 |
| [templates.js](templates.js) | 模板浏览、预览、选型和驱动兼容提示。 |
| [views.js](views.js) | 浏览器界面与交互逻辑。 |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
