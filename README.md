# AIPPT 可视化工作台

本机运行的轻量 PPT 制作平台：上传资料，生成并讨论大纲，自动制作初稿，在画布手动编辑或框选让 AI 修改，导出原生可编辑 PPTX。

## 启动

```powershell
.\setup-aippt.ps1   # 新电脑首次安装
.\start-aippt.ps1
```

打开 [工作台](http://127.0.0.1:8080/)。主模型、生图模型、界面主题在独立设置页管理。凭据只在服务内存，重启后在网页重新配置。

## 当前交付

- 资料、大纲、编辑、记录、设置分区；支持批量上传 PDF、DOCX、PPTX、TXT、Markdown、CSV、XLSX 和图片。
- 大纲支持 AI 聊天、手动改字、讲稿与视觉建议、增删和排序、独立版本保存。制作时冻结当前大纲，保持页数、顺序、ID、标题和讲稿。
- 基于 PPT-master 固定版本改编为 18 个小 Skill，其中 15 个接入当前工作流，另 3 个扩展方法仅作参考。每个阶段使用相关方法，制作过程无需人工协作或逐阶段审批。
- 编辑器支持对象拖动/缩放、双击改字、字体与样式、多选、对齐/分布、键盘微调、增删/复制/层级、图片、表格单元格、图表数据、页面管理、持久化撤销重做。
- 文字、形状、表格和图表按原生对象导出；PDF/实际页图使用本机 PowerPoint。

[交付与操作说明](交付说明.md) · [完整技术文档](AIPPT智能体技术实现文档.md) · [Skill 接入与来源](app/docs/lightweight-skills.md) · [安装开发](app/README.md)

真实模型全流程记录在 [阶段验证](experiments/stage-delivery-20261201/README.md)，单独的浏览器编辑验证在 [画布验证](experiments/stage-canvas-20261201/README.md) 和 [多选验证](experiments/editor-multiselect-20261201/README.md)。

平台提供常用编辑能力；母版、动画/TTS/视频、任意外部 PPTX 的完整保真导入仍不等同于 WPS/Office。PPT-master 的方法已按平台职责改编，并非原仓库所有脚本均可直接运行。替代前的方案和状态在 archive/。
