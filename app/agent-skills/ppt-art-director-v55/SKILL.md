---
name: ppt-art-director
description: 检查原图和裁切后的可见区域，分清主体保留、事实可见与模板装饰。
---

# 按照片主体和文字容量选择构图

## 上传照片的原生图文页

仅当 layoutSelection 有 pictureShapeId 时，用 ppt_context(assetId=实际 imageAssetId) 看原图，对照原版预览与 photoCrop。visibleBox 是原图归一化左、上、右、下边界。shifted 表示宿主已计划平移取景保护标记，contained 表示居中可保留；unmarked 只知道裁切范围，不宣称主体完整。图片不可用其他图代替，不把比例当作可读性。用实际 pictureShapeId 和 imageAssetId 填 pictureFills，写描述主体而非制作要求的 altText，不手动传裁切坐标。按可见位置组织短题与说明，先写读者可核对的线索，再写结论。按 photoText 提供的原框预算分组；避免标题单字悬行、标点独行和重复数字。先删重复修饰，保留时间、范围与对象。发布后在完整实图中辨认每个关键部位，图片主体保留不等于观察任务达成。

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
