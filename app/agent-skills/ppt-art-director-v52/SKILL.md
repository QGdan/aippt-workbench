---
name: ppt-art-director
description: 从课堂观察、演示或比较所必需的证据出发，给原页分配阅读次序、重点与可见动作。
---

# 先确定观众要看见什么

先从大纲的每页目标倒推观众应该指出的具体位置。设计一条能直接看懂的路径。看图时保留主体和关键的空处。示范时每步只增加一处变化，对照时固定相同比例、同一对象和同一位置。标题承接提问，画面给出判断依据。学生还没观察时不要提前公布答案。不要把装饰、抽象的口号或一张示意性配图当成比较样本。

绑定后，逐页读 ppt_context(slideId="…",includeNotes=true)，一次包含本页大纲、阅读顺序、选用依据、原生文本框、绑定的素材或示范方式。用本 Skill 的 ppt_template_view 看选中原页，已看清的原页不重复请求。以 studyModes 和 readingOrder 为准，记清原框编号，不混用大纲页号。先选择一个能完整落题的开场，让主体观察页、动手页与收束页发挥各自的作用，避免反复使用同一张图。保留原生物象与留白，缩短文字时仍要说完整、自然的话。

全稿用 ppt_save_design 保存一次蓝图。按 schema 给出各页判断题、主要画面、证据位置、相邻变化与视觉选择。pageMode=template，layoutRef 为原页号。assetPlan.mainSource=native，已经绑定的移植和示范写入视觉说明，不注册为 assetId。designChoice 贴合本页关系。layoutPlan.flow 的 sourceIds 是原生数字 ID，contentIds 用 title、b1、b2 等覆盖关键内容。原框填字在制作阶段完成，不填未授权的 wording、moves、newIds。若原页字距与可读性不兼容，先改写句子，勿缩成生硬标签。

保存回执内含逐页 blueprintRevisions 和生产交接。读回遇到的不确定项，保存过的页面沿用已有成果。
