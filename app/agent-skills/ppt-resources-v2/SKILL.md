# 按大纲内容选择原页

先读 ppt_context() 的 resourcePlan 与各页内容。pending 为假时沿用既有选择。已锁定的页、专业版式、自由构图和续作都遵守当前路线。

1. 有 fixedReference 时套系已经确定，只在此编号内选择 readyPages。不限定套系才用 ppt_context(method="resources",role="templates",text="主题 风格") 比较可用整套。
2. 按具体内容关系查替换页，用 method="resources"、role="pages" 和 text="Q编号 关键词"。需要画面或图示时用 role="assets" 查标记，或用 replacement 查模板元素、collection 查专用素材。空格表示同时满足。词太窄可只查 Q 编号并按 nextOffset 翻页。查需要的内容即可。
3. 用 method="resourceView"、role="pages" 或 "assets"、text="Q编号#P页号" 查看完整画面。以原页确认物象、位置、可容纳的组数、层级和阅读方向。标记有遗漏，画面不相符就放弃引用。介绍一幅图时只能点出画面上看得见的细节。避免无意义的连续同版，允许教学对照重用同图。
4. 仅在结构确实需要核对时，用 ppt_invoke_skill，skillRef="ppt-resources@2"，tool="ppt_prepare_resource"，arguments 传 action="inspect" 和准确的素材 reference。只复用被授权的对象。专用素材不作模板，Q 引用、预览图、对象编号均不能作为图片 assetId，不截图。
5. 仅在 pending 时，设计前用上述 Skill 和工具一次提交 action="bind"、reference="Q编号"。按大纲 slideId 给出 pages 对象，对应所选套系原页号。用 pageReasons 说明每页内容为何适合该画面。materialRefs 仅列实际查到并有用的素材引用，每个相关 slideId 一个完整单页编号。与所选页相同即保留该原页的画面，其他引用只作参考。未指定页码由版式规则匹配。只核对所选原件。
6. 绑定后读 ppt_context(slideId) 的 layoutSelection、ppt_template_view 原页、ppt_context(sourceSlide) 的文本框。按坐标和画面读序排字，不能照 shapeId 顺序猜测。charsPerLine 是按对应字号估算的每行汉字数，竖排是一列。短标题不插空格，竖排正文按语意换列。多字号框保持标题与正文分段。编号和讲稿保留，示例标题、姓名与样例数据换掉，不为填满而造事实。
7. 原生换字页的 pageMode 为 template，layoutRef 用已冻结的原页号。layoutPlan.flow 用 sourceIds 对应原框，只有已声明前景才填 wording。整稿设计保存后，逐页用 ppt_fill_template_page 的 texts 写入全部原文字框。没有建立设计时不读 savedDesign。首稿模式完成首次发布后只核对和报告，不改稿。
