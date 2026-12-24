# PPT检查工具

当前采用“脚本检查确定性条件，模型判断视觉和语义，按问题定向修复”。不要求每次整稿重复审核，也不把检查零错误等同于用户认可视觉效果。

## 统一入口

```powershell
$env:PYTHONPATH="$PWD/app/src"
python -B -X utf8 -m pptflow check --project <项目目录> --output <报告.json>
# 需要检查更多交付属性时，复用固定版本的上游检查器：
python -B -X utf8 -m pptflow check --project <项目目录> --upstream
# 对比两次构建的实际页图、备注、图表/工作簿和媒体：
python -B -X utf8 -m pptflow check --project <项目目录> --compare-build <改稿前构建ID>
```

工作台Agent已有的`inspect_build(upstream=false)`与CLI调用同一个`checks.check_presentation`；`render_office`导出后也使用该服务。报告带文稿、构建和PPTX哈希，已有Office证据必须与当前文件一致。工具不调用模型、不启动Office、不修改稿件；有错误CLI退出1，执行失败退出2。

1.12.0的Codex MCP也复用此入口。`ppt_check(beforeBuildId)`与CLI构建比较调用同一`compare_builds`，按真实关系核对包部件、备注与已有Office像素，不重新导图、不调用模型；缺少有效Office证据时图像比较明确not_run。

| 检查 | 复用实现 | 结果范围 |
| --- | --- | --- |
| 当前构建、冻结资源、包和对象映射 | `audit.inspect_structure` | 具体页/对象和重建建议 |
| 原生图表缓存与嵌入Excel | `audit.chart_data`，包括Office导入稿 | 核对类别、系列名称、数值和工作簿；对照项目数据集 |
| 文字、表格和原生对象/备注清单 | `office_bridge.inspect_office_package`、`checks.native_content` | 表格逐单元格核对，备注与预期文字对照；不声称已编辑 |
| 同版PDF/PNG与文字边界 | `quality.inspect_export`→`audit.inspect_office` | 复用现有PowerPoint测量和逐文件哈希；没有导图时not_run |
| 可移植性、媒体、字体和播放属性 | 固定vendor的`pptx_delivery_check.py` | `--upstream`按需启用；错误与建议分开 |

自然语言事实仍需资料回查，视觉关系仍需看实际页图。图表对照的是冻结项目数据集；源CSV与业务口径的对应关系需要来源绑定或案例断言，不能凭包检查推断。对象数量只能证明原生结构，不能证明编辑保存已经成功。

需要编辑往返时，复用已有`python -m pptflow render --project <目录> --edit-probe`及`render-office.ps1`，在独立副本修改、保存、重开。COM执行、图表编辑和回读仍走同一渲染器，不另写一套Office驱动。生产原稿保持。检查工具不强制每次运行此项。

## 开源复用范围

直接调用项目已固定的[PPT-master交付检查器](https://github.com/hugohe3/ppt-master/blob/main/skills/ppt-master/scripts/pptx_delivery_check.py)，继续使用其SVG检查与原生导出器，不更新vendor或复制网上新版本。图表与工作簿分别验证的依据也可参照[python-pptx Chart Data说明](https://python-pptx.readthedocs.io/en/latest/dev/analysis/cht-chart-data.html)。本轮新增的是统一编排及项目数据核对，未再引入一套PPT生成引擎、审核服务或人工审批层。

`presentation@21` 至 `@25` 有发布收据时，查页图、质检与最终判定均使用该收据指定的构建和 Office 导出批次；同一构建再次导图不会替换历史交付。`beforeBuildId` 的比较目标是此次检查的已发布构建及其页图，不是更新但未发布的构建。未发布的草稿仍可按当前构建检查；已发布但证据无效时不能回退成最新导图。

已保存稿续作的零模型预检单独固定其构建内的 Office 报告路径与哈希；同一构建后来重导不会替换该预检。无路径的历史收据优先按本次任务的首稿记录定位，若无首稿记录，只复用原构建内唯一匹配哈希的批次。原批次不能核验则停止恢复，不重发模型请求。

## 当前最小验证入口

`workflow/check-codex-ppt-live.py` 默认只预览一页范围，用户授权后显式 `--run` 才通过工作台内存连接执行。旧八页专用压测脚本和产物已清理。检查复用 CLI `check`、`render --edit-probe` 及现有数据/Office服务，不另写一套审核引擎。

1.14.0修正原版适配的误报：备注按实际notesSlide关系读取，不能假设与页号同名；表格使用Office实际边距，旧回执可从同版PPTX回查，避免统一扣9pt；单行轻微横向宽差需有COM行数证据才作为提示，多行、离画布和表格溢出仍报错。模块外接框相交只作为视觉建议，上游原始报告保留。
