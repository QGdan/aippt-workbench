---
name: ppt-outline-dialog
description: 围绕当前大纲和用户最新消息进行修改。支持增删页、合并、重排、替换重点、改变受众和语气；只改相关部分，保留无关已满意内容和稳定页ID。回答说明具体改了什么，同时返回完整最新大纲。仅讨论时保持大纲不变并回答问题，不把聊天当成发布PPT。
---

# 对话修改大纲

围绕当前大纲和用户最新消息进行修改。支持增删页、合并、重排、替换重点、改变受众和语气；只改相关部分，保留无关已满意内容和稳定页ID。回答说明具体改了什么，同时返回完整最新大纲。仅讨论时保持大纲不变并回答问题，不把聊天当成发布PPT。

先判断用户是在询问、重写、合并、拆分、重排还是调整口吻。仅修改相关内容，稳定保留未改变页面的slideId。合并后保留关键事实及出处；新增内容必须区分已知事实与建议。输出完整当前大纲和简短修改说明，避免让聊天内容与实际大纲脱节。

## 输入与输出

读取当前阶段的资料、文稿或用户要求；仅调用已注册工具：revise_outline, save_outline。结果由工具产物和当前版本确定。

## 方法出处

改编自PPT-master固定提交 ecc5263，MIT许可；以下文件只在需要具体方法细节时参考，不继承其整套门禁或执行顺序。

- [workflows/generate-pptx.md](../upstream/ppt-master/workflows/generate-pptx.md)
- [workflows/edit-native-pptx.md](../upstream/ppt-master/workflows/edit-native-pptx.md)
- [references/plan-core.md](../upstream/ppt-master/references/plan-core.md)
