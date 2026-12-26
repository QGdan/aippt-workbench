# 演示文稿配色：来源与首稿决策

当前版本：1.22.42（未打包） · 默认工作流 `presentation@62` · [当前验收](../../workflow/audit-resolution-1.22.md#acceptance-1-22-42)

设计参考核对日期为 2026-12-07。首稿风格合同 6 适用于新任务，无模板新建任务使用上下文合同 4。当前工作流的色值和角色由宿主随新任务保存。查一次具体制作时，以该任务的配色记录、PPTX 对象和 Office 页图为准。

| 设计来源 | 原项目的做法 | 在工作台如何使用 |
| --- | --- | --- |
| [归藏 PPT Skill](https://github.com/op7418/guizang-ppt-skill) | 杂志与瑞士风格各有主题纪律。瑞士页用网格、字级与集中出现的高饱和色组织重点。 | 先确定读者应先看到照片、结论还是比较关系。把最醒目的色留给这个焦点，用共同的对齐线组织其余信息。 |
| [Peg Design System](https://github.com/v0id-byte/peg-design-system#colour-palette) | 暖白纸面与墨色正文形成基本阅读层，强调色和危险色承担不同含义。 | 标题、证据、图注先以字级、字重和位置拉开。仅对材料支持的业务异常使用风险色。 |
| [Material Web 色彩角色](https://material-web.dev/theming/color/) | 表面、主色容器、错误状态各自有相配的前景色。 | 为普通页底、强调色块和异常数据色块各选可读的前景色。换底色时一起换文字色。 |
| [IBM Carbon 数据可视化色板](https://carbondesignsystem.com/data-visualization/color-palettes/) | 区分类别、顺序强度和告警三种配色任务。 | 同一系列跨页沿用颜色。无序类别用可分辨的色相，递增量用有序明度，阈值和异常配具体标签。 |
| [W3C 文字对比](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) 与 [颜色的使用](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html) | 普通文字 4.5∶1、大字 3∶1；通过文字、形状等提供第二种识别线索。 | 借用这些 Web 指标检查平底色上的演示文字。图片上的文字要看实际裁切与局部底色，投影场景优先选对比余量更大的组合。 |

## 推荐原版后的配色

制作前先看已保存大纲的逐页选择。`layoutSelection.sourceSlide` 有编号时，按原版预览和实际文字对象继承主题、母版及前景色。值为 `null` 时独立制作 SVG，有同套原版的页面沿用其视觉层级。整稿无模板时根据内容与素材确定色彩角色。换版操作见[工作台说明](workbench.md#制作前逐页换版)。

绿金完整原件 `green-gold-report@4` 的第 4、7、12 页换图后，按实际裁切检查照片边缘和相邻文字的对比。绿金独立第 7 页只换字，保留原图。蓝金扬帆的 8 个适配页沿用各自原版配色。上述内容是设计指引，1.22.2 已验证单张真实预览标注，尚未验证新版整套制作流程。

## 如何作一次配色决定

- **影像导读。** 照片本身已有鲜明色彩时，用中性表面、深色正文和局部强调承托图片。图注只解释读图所需的事实，投影时检查小字是否清晰。
- **并列比较。** 主结论用一个强调色，基线和注解用中性色。同一指标在标题、图例和后续页中保留同一语义。业务异常用实际数值或状态表述，配合线型或符号区分。
- **沿用用户的原版。** 从当前页上实际使用的主题、文字与背景推导新增对象的颜色。遇到母版、局部覆盖或照片背景时，看真实 Office 页图再决定。

提示、警告、免责声明、来源、署名、编号、溯源信息、审核与制作说明都放入对应页演讲者讲稿。制作阶段可用 `speakerNotesAppend` 追加新说明。页上直接写明条件和影响，如“若运输延迟，预计下周到货”。避免用警示框或颜色暗示预测已成事实。

工作台的具体角色、色值与前景配对读取[配色实现](../src/pptflow/agent/codex_context.py)。设计阶段执行[首稿设计 Skill](../agent-skills/ppt-art-director-v12/SKILL.md)，制作阶段执行[原生制作 Skill](../agent-skills/ppt-upstream-author-v12/SKILL.md)。

历史任务按冻结方法回查[设计 @10](../agent-skills/ppt-art-director-v10/SKILL.md)和[制作 @10](../agent-skills/ppt-upstream-author-v10/SKILL.md)。

设计 @47 的单页风格见 [styles.json](../agent-skills/ppt-art-director-v47/styles.json)。色板只应用于可控背景，底板按各色标检查前景亮度对比，照片和复杂背景仍需整页复看。

案例迁移见 [languages.json](../agent-skills/ppt-art-director-v47/languages.json)。题头、空间、字级和颜色共享同一案例来源，原生组合默认保留原色，显式选择 harmonize 才重映射。
