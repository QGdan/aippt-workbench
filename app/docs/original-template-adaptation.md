# 单套原版模板内容适配

当前可用蓝金扬帆、绿金完整原件和绿金独立单页三个私有包。详见[选版范围](template-packs.md)。以下为早期蓝金适配记录。全库扫描和标注仍暂停。源码仅保存适配清单，不包含外部模板的PPTX、预览、下载引用或账号数据。

`presentation@16`把路线与驱动分开；原生模板任务冻结模板规则来源，只提供模板填页工具。样例与保护对象角色来自包清单，不按 logo、日期等词语猜测删除。新版文字填充保留未改段落与混排 run；无变更直接复用原字节。含字段或软换行的复杂文字变更需明确槽位后处理，不静默压平。

2026-12-04仅对同一原版第7页做本地换标题/正文、设计结构比较、实际导图及独立文字/图片编辑保存，模型调用为零。原生图表换数据、完整页型能力与任意外部模板仍未验证。可复用 `workflow/check-native-template-fidelity.py --local-page`，不再创建八页压测。

原版保持以实际PPTX为依据：复用固定版本PPT-master的 `clone_presentation_slides` 选择或复用页面，保留原母版、布局、渐变、照片和未声明替换的原生图形。已有 `fill_slide` 修改原文字；图表、表格和复杂关系图继续复用现有SVG到DrawingML及数据物化实现。新增的代码只负责把这些原生对象及依赖装入原版的内容区。

| 工具 | 行为 |
| --- | --- |
| `ppt_template_view` | 读取已由PowerPoint导出的实际原版页图，不重新渲染 |
| `ppt_fill_template_page` | 填充原文字；只替换清单声明的内容对象，可在实际内容区增加透明SVG和原生图表/表格 |
| `ppt_patch` | 成稿后沿用原有对象映射定向改稿 |
| `ppt_publish / ppt_check / ppt_view / ppt_record_review` | 复用构建、实际导图、脚本检查与阶段/轮次收据 |

`workflow/template-profiles/blue-gold-sail.json`记录实际原版页号、可替换对象、内容区、标题框例外和取自原版的主题。坐标区按该模板检查，不再套用通用y174..488正文框。图表占位边界从已有类型坐标自动补全，缺失的SVG画布属性由宿主补齐。母版和照片不是可随意覆盖的背景底图。

原模板的样例图表、占位照片或卡片被替换后，该页旧动画时间线不再适用，导出时清除，避免悬空动画引用导致PowerPoint拒绝打开。本轮交付静态可编辑页面，不声称保留动画。其他页面的原时间线保持。

来源名称、原文定位、合成资料说明与审核标签留在真实备注和任务记录；最终页面不强制添加来源页脚、英文眉题或制作说明。样本范围、拟议状态、单位等影响事实理解的限定放入正文。用户明确需要可见引文时另按需求处理。

模块外接框相交只是视觉提示，不等同于实际内容遮挡。宿主保留上游原始质量报告，并仅把此项分类为建议；文件、资源、数据、画布、实际文字边界和内容区保护仍按真实错误处理。实际页图由制作智能体按阶段/轮次自查，不新增独立审核模型或固定返修次数。

```mermaid
flowchart LR
    A[冻结八页大纲与原资料] --> B[读取原版页图和适配清单]
    B --> C[设计蓝图与事实映射]
    C --> D[原文字填充 + 内容区原生对象]
    D --> E[复用原版克隆与现有导出器]
    E --> F[PowerPoint实际页图与脚本检查]
    F --> G[阶段/轮次审核记录]
    G --> H[定向修改受影响对象]
    H --> F
    G --> I[同版PPTX/PDF与编辑保存回查]
```

发布同一套本地模板：

```powershell
python -B -X utf8 workflow/publish-original-template.py --source <原版PPTX> --render <实际Office导出目录> --id blue-gold-sail --title "蓝金扬帆 · 原版内容适配" --revision 1 --profile workflow/template-profiles/blue-gold-sail.json
```

后续只做单页最小验证。以下命令默认预览，不消耗模型额度；用户明确授权后才加 --run：

```powershell
python -B -X utf8 workflow/check-codex-ppt-live.py --directory <单页目录> --slide P03 --template blue-gold-sail --goal-file <单页制作要求.txt>
python -B -X utf8 workflow/check-codex-ppt-live.py --directory <本轮目录> --phase refine --goal-file <改稿要求.txt> --review-slides P03
python -B -X utf8 workflow/check-native-template-fidelity.py --directory <本轮目录> --source <原版PPTX> --profile workflow/template-profiles/blue-gold-sail.json --output <保持性证据.json>
```

旧绿金包仍为原有驱动的文字填充能力；它不是本套图表、表格和关系图适配的替代验证。明确选择的私有包才进入原版路径，自动选型不扫描外部库。当前实际结果与开销见[本轮记录](../../workflow/template-adaptation-report.md)。
