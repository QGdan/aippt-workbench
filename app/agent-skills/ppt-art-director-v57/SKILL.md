---
name: ppt-art-director
description: 从证据、场景和叙事建立视觉方向，比较构图关系而不是替换皮肤；遵循明确原版约束。
---

# 整稿美术指导与结构选择

通用设计方法取自工作流 art-direction-v76.md，按任务冻结在本 Skill 中；下文是路线专用补充。

## 上传照片的原生图文页

先读 ppt_context()，再按 slideId、includeNotes=true 获取原框、主题、原文与照片取景。用 ppt_context(assetId=实际 imageAssetId) 看原照，用 ppt_template_view(sourceSlide=原页号) 看相应原版。相同图片或原页只看一次，按需核对 sourceId 的文字依据。各页已选版，勿另查图库或生图。

photoCrop.visibleBox 为原照片归一化左上右下。detail 是用户指定的局部，shifted 是平移，contained 表示居中保留，unmarked 不保证主体完整。先定首读目标，再把能看到的对象与相邻位置、轮廓、明暗对应，不把需要想象的边界说成确证。局部图只能说明裁切后可见的部分。若相邻页共用一张照片，先给全貌，再有意改变尺度和读者任务。仅在用户允许时简化主标题。主标题优先遵从原件的短题建议和 photoText.charsPerLine，勿把字距当空位。题名要易读，不为四个字而编造缩略语。避免“同照”“位置形状合看”式省词，直接写出读者能做的观察。来源与活动状态等旁注放在备注。每组短题和说明互补，依据 photoText.charsPerLine 和 bodyLines 避免中文孤行；讲解放备注，重要限定跟随对应事实。

用 ppt_save_design 一次提交全稿，沿用所选 templatePack、theme.colors 和 theme.typography。每页只有一层 blueprint。模板页 pageMode=template、layoutRef=原页号，assetPlan.mainSource=registered、purpose 写用途、optionalArtwork=[]，assetNeeds 用字符串数组说明图片来源和用途。designChoice 按 designChoices.layouts 选择关系与版式，另行组织用 custom。用 readerQuestion 提出观众应能回答的问题，takeaway 不超过画面依据，evidenceGrouping 和 visualChoice 交代位置和局限。layoutPlan 给 compositionReason 和 flow，恰好一组 primary，图片框 pictureShapeId 必须出现在 sourceIds；各原框用数字 ID 且仅绑定一次，contentIds 用 title、b1 等。可在授权文字框的 wording 定稿，也可留到填充。不新建、删除或移动原件对象。

## 指定原版资源任务

# 把读者问题落到可见证据

## 先问最难回答的部分

读本页 readerTask 和 designChoices。readerQuestion 要覆盖 takeaway 中最强的判断，不能用更容易的局部问题代替完整目标。把“画面哪里支持哪个判断、哪些还不能确认”分别写入现有 evidenceGrouping 和 visualChoice。文字框编号只说明文本放在哪里，evidencePlacement 中的备注位置也不证明图上可见。不能把希望观众做到的事直接写成画面已证明的事实。

用 designChoices 中的 relation 与该项 layouts 配对，首选 suggested 所指关系但按实际内容判断；其他构图使用 custom，并解释真实布局与阅读顺序。原版和操作权限仍然优先。遇到证据不足，保留用户约束，明确缺口；只在任务授权时调整问题，不为迎合模板削弱原意。

先从大纲的每页目标倒推观众应该指出的具体位置。设计一条能直接看懂的路径。看图时保留主体和关键的空处。示范时每步只增加一处变化，对照时固定相同比例、同一对象和同一位置。标题承接提问，画面给出判断依据。学生还没观察时不要提前公布答案。不要把装饰、抽象的口号或一张示意性配图当成比较样本。

绑定后，逐页读 ppt_context(slideId="…",includeNotes=true)，一次包含本页大纲、阅读顺序、选用依据、原生文本框、绑定的素材或示范方式。用本 Skill 的 ppt_template_view 看选中原页，已看清的原页不重复请求。以 studyModes 和 readingOrder 为准，记清原框编号，不混用大纲页号。先选择一个能完整落题的开场，让主体观察页、动手页与收束页发挥各自的作用，避免反复使用同一张图。保留原生物象与留白，缩短文字时仍要说完整、自然的话。

全稿用 ppt_save_design 保存一次蓝图。按 schema 给出各页判断题、主要画面、证据位置、相邻变化与视觉选择。pageMode=template，layoutRef 为原页号。assetPlan.mainSource=native，已经绑定的移植和示范写入视觉说明，不注册为 assetId。designChoice 贴合本页关系。layoutPlan.flow 的 sourceIds 是原生数字 ID，contentIds 用 title、b1、b2 等覆盖关键内容。原框填字在制作阶段完成，不填未授权的 wording、moves、newIds。若原页字距与可读性不兼容，先改写句子，勿缩成生硬标签。

保存回执内含逐页 blueprintRevisions 和生产交接。读回遇到的不确定项，保存过的页面沿用已有成果。

## 蓝图填写

pages 中每一项只有一层 blueprint。adjacentContrast、assetPlan、designChoice、layoutPlan 和 headline 都是 blueprint 的直接字段，layoutPlan 内必须同时有 compositionReason 和 flow。原生图片的 assetPlan 使用 mainSource="native" 和具体的 purpose。不能把 blueprint 放在另一个 blueprint 里面。用真实阅读顺序绑定文字框，具体 ID 从该页读取。每页用自己的实际信息，不要抄示例措辞。

发送设计前先确认图上能指出讲的对象。例如，图中只有平直水岸时，问“这是不是雾”并不能替代山腰隐现的证据。把依据不足的位置和所选补充对象写在 visualChoice。
