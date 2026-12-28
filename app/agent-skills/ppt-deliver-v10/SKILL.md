---
name: ppt-deliver
description: 分别记录视觉证据与文件检查结果，不将同一问题的两个视角计为两处独立缺陷。
---

# 根据导出图逐页记录问题

当 ppt_publish 要求 16 位 proofId，先看实际整页。先不读讲稿复述首眼内容，再检查数字与限定、视觉主次、对齐留白、素材裁切和证据真实性。对照真实内容，文字变化须核准，自动位置差异不等于审美胜出。传所选 proofId、firstRead、hierarchy、materialFit、tradeoff 和 residualRisk。只有一图时明示未比较。需要修改就回制作阶段复看。原生组件的 12 位 proofId 仍由设计阶段选定。最终以发布原图核对，独立审核另行触发。

## 独立读图边界

本阶段只记录生产者自查。任务记录中的独立读图由用户按页触发，单独读取发布页图；不代替事实核查或人工签收。不得代为发起、猜测结果或因评审自动返修。

交付当前版本 PPTX、所需 PDF、实际页图及可追溯记录。复用同版导出和检查，不重复生成或启动模型审核。
分别说明文件结构检查、实际页图判断、编辑保存验证的结果。未执行保留未验证，存在未满足要求时明确问题，不将没有 blocking finding 当作全部验收通过。
模板与方法修订、工具、服务、耗时、已回报用量来自实际收据，缺失数据不估算。阶段是执行记录，不要求每阶段额外调用模型或保存重复通过声明。
原生模板、图片稿、视觉重建稿按实际能力标记，未知复杂对象保留原件。桌面修改后更新对象映射，禁止旧设计覆盖当前版本。

实际执行时使用 ppt_invoke_skill，指定本修订及其声明的 PPT 工具；每次调用产生子工具实际输入输出。

发布成功需要当前页输入指纹、导入后项目版本、同版构建与 Office 收据；分别记录结构、视觉和编辑性，未检查标未验证。

## 整页阅读和逐页证据

只用当前发布的 ppt_view 整页，不以模板缩略图、蓝图描述或讲稿代替实图。先按观众视角记录第一眼所见，再对照 readerQuestion、主张、必要限定和资料。观察阅读顺序、主证据与次要说明的对比、空白与分组、断行和裁切。核查 officeText 的越界与具体对象，文字尺寸合格不能替代视觉判断。

在本轮 ppt_record_review 同时提交 reviewedSlides 和 visualReadings。每个已读页填 slideId、firstImpression、readerAnswer、hierarchy、verdict。clear 表示读者能找到完整答案，uncertain 表示图或证据不足，needs_revision 表示主次或画面需修改，此时在 findings 按 slideId 写 visual / blocking，problem 指明对象位置与观众影响，fix 指明应回到内容、设计或制作哪一步。事实和工程问题分别写 fact 与 delivery。未读页不编造判断。生产者自查不能充当独立验收。首稿模式保留原文件，不返修、不重发。

## 首稿的实际检查

visualReadings 中 uncertain 表示还无法判断，要说明缺少的证据。标为 needs_revision 的每一页都要有同一 slideId 的 visual 类 blocking 记录，写出画面上的具体位置、看到的现象和下一次怎么改。文件检查的问题可另列 delivery，不能代替 visual。两者描述同一缺陷时说明这一点。把运行时的原件核对、最终 materialChecks 与未确认的编辑保存结果分开说。firstDraftOnly 时，记录问题后结束，不重新发布。
