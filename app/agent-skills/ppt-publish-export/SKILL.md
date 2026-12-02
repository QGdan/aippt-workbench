---
name: ppt-publish-export
description: 输出当前稿的可编辑PPTX与预览，用户请求PDF时再运行实际导出。核对产物对应当前页数和修订，保留图片与原生对象。区分已经生成的格式和未导出的格式。用户生成后直接进入编辑器，不创建额外签字步骤。
---

# 编译与导出

输出当前稿的可编辑PPTX与预览，用户请求PDF时再运行实际导出。核对产物对应当前页数和修订，保留图片与原生对象。区分已经生成的格式和未导出的格式。用户生成后直接进入编辑器，不创建额外签字步骤。

先生成当前修订PPTX和网页预览，确认可下载文件属于当前稿。用户需要PDF/真实页图时调用Office导出，不能拿网页截图冒充Office渲染。导出完成返回实际路径及限制，不执行上游完整脚本或额外审核流程。

## 输入与输出

读取当前阶段的资料、文稿或用户要求；仅调用已注册工具：build_preview, render_office。结果由工具产物和当前版本确定。

## 方法出处

改编自PPT-master固定提交 ecc5263，MIT许可；以下文件只在需要具体方法细节时参考，不继承其整套门禁或执行顺序。

- [workflows/profiles/quick-generate.md](../upstream/ppt-master/workflows/profiles/quick-generate.md)
- [references/executor-base.md](../upstream/ppt-master/references/executor-base.md)
