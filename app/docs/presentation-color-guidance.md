# 演示文稿配色：来源与首稿决策

核对日期：2026-12-07。以下是本项目用于 PowerPoint 首稿的设计方法。当前工作流的色值和角色由宿主随新任务保存。查一次具体制作时，以该任务的配色记录、PPTX 对象和 Office 页图为准。

| 设计来源 | 原项目的做法 | 在工作台如何使用 |
| --- | --- | --- |
| [归藏 PPT Skill](https://github.com/op7418/guizang-ppt-skill) | 杂志与瑞士风格各有主题纪律。瑞士页用网格、字级与集中出现的高饱和色组织重点。 | 先确定读者应先看到照片、结论还是比较关系。把最醒目的色留给这个焦点，用共同的对齐线组织其余信息。 |
| [Peg Design System](https://github.com/v0id-byte/peg-design-system#colour-palette) | 暖白纸面与墨色正文形成基本阅读层，强调色和危险色承担不同含义。 | 标题、证据、图注先以字级、字重和位置拉开。把告警色留给材料中确有依据的异常或风险。 |
| [Material Web 色彩角色](https://material-web.dev/theming/color/) | 表面、主色容器、错误状态各自有相配的前景色。 | 为普通页底、强调色块和告警色块各选可读的前景色。换底色时一起换文字色。 |
| [IBM Carbon 数据可视化色板](https://carbondesignsystem.com/data-visualization/color-palettes/) | 区分类别、顺序强度和告警三种配色任务。 | 同一系列跨页沿用颜色。无序类别用可分辨的色相，递增量用有序明度，阈值和异常配具体标签。 |
| [W3C 文字对比](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) 与 [颜色的使用](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html) | 普通文字 4.5∶1、大字 3∶1；通过文字、形状等提供第二种识别线索。 | 借用这些 Web 指标检查平底色上的演示文字。图片上的文字要看实际裁切与局部底色，投影场景优先选对比余量更大的组合。 |

## 如何作一次配色决定

- **影像导读。** 照片本身已有鲜明色彩时，用中性表面、深色正文和局部强调承托图片。来源放在图下，仔细检查小号图注在投影时的可读性。
- **并列比较。** 主结论用一个强调色，基线和注解用中性色。同一指标在标题、图例和后续页中保留同一语义。风险由文字或符号再次说明。
- **沿用用户的原版。** 从当前页上实际使用的主题、文字与背景推导新增对象的颜色。遇到母版、局部覆盖或照片背景时，看真实 Office 页图再决定。

工作台的具体角色、色值与前景配对读取[配色实现](../src/pptflow/agent/codex_context.py)。设计阶段执行[首稿设计 Skill](../agent-skills/ppt-art-director-v10/SKILL.md)，制作阶段执行[原生制作 Skill](../agent-skills/ppt-upstream-author-v10/SKILL.md)。
