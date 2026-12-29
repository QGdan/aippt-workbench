---
name: ppt-chapter-layout
description: 用真实文案和原图比较不同阅读路径，选用可编辑方案，不代替正式发布。
---

# 章节内的编辑式构图试排

仅适用于 studyPages 中尚未写入的自由正文页。先用设计 Skill 保存本章完整蓝图。代表正文或在图像尺度、视线入口、标题轴选择上有实际歧义时优先试排。不要每页机械调用。数据图表、机制图、原件、额外插画或需要特殊措辞的页按原工作单制作，不为试排删掉必要信息。

1. 使用本 Skill 的 ppt_study_page：传 slideId 和 assetId（本页已核对的原图，蓝图 mainSource=registered），或 slideId 和 focus（明确主张的原始要点 bN，mainSource=editable）。不能仅因排第一就认定主张。若主张与标题同义，改用有独立信息的依据，或放弃试排自行设计；不允许用两个大字区复述同一句话。两类都用蓝图 headline 和大纲原文。
2. 试排只返回 PowerPoint 实图，不改蓝图或写页。看视线从哪进入，第二眼能否核对证据，注释是否紧邻主体，是否有真实留白和字级差，是否与前后页重复。不要选越框、断字或削弱证据的候选。只有一张可用时不得声称比较过两个版式。
3. 采用时仍调用 ppt_study_page，只传 slideId、proofId 和可从画面验证的取舍 reason。返回 page_ready 即已按所选方案写好可编辑页，不再调用 ppt_write_page 覆盖。若都不合适，保留原蓝图按需加载 ppt-svg-author@1 自行写该页，不必再试排。不要发布或要求自动返修。
