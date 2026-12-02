# 上游与依赖记录

原生写出使用 npm 包 `pptxgenjs` 4.0.1（MIT，Brent Ely），依赖锁及完整性摘要在 `package-lock.json`，原许可证随安装位于 `node_modules/pptxgenjs/LICENSE`。Node 编译器调用该公开包，未复制其实现。

SVG 转换器固定为 `JamieJustTang/svg2pptx-skill` 提交 `876c188e34fefc3c4e24919494c752edf25d1ae9`，保存在 `../PPT技术路线验证/fusion/vendor/svg2pptx/`，MIT 许可证保留在原目录。它的转换核心来自 Hugo He 的 PPT Master；上游许可证同时声明了该来源。WF05 已通过独立适配器接入，源码哈希清单为 `config/svg-vendor.lock.json`；研究目录保持原位。

浏览器测量使用 Playwright 1.62.1（Microsoft，Apache-2.0），由 package-lock.json 固定。SVG 原生写出依赖 python-pptx 1.0.2（MIT），作为基础依赖安装。当前不采用上游整图光栅化回退，复杂特征按适配报告保留阻断或明确的局部图片。

本机 SVG 样本来源及许可保存在 `../PPT技术路线验证/svg-web-lab/research/`：Noto Emoji（Google，Apache-2.0）、draw.io（jgraph，Apache-2.0）、周期表（2012rc，CC BY 3.0）、心脏图（Wapcaplet，CC BY-SA 3.0）。`work/project.json` 的 provenance 指向该研究记录；它们是验证素材，外部分发须继续保留相应署名与许可。新增 mixed-rotation.svg 为项目合成测试素材。

Python 依赖 pydantic 2.12.5（MIT）、lxml 6.0.2（BSD）、Pillow 11.3.0（HPND）和 openpyxl 3.1.5（MIT），版本与已安装环境通过 doctor 核查。发布分发包时需一并保留所分发依赖的原始许可证。

示例照片来自本次会话用户提供素材，生成来源与外部分发授权未验证；用于本地开发验证，不作为公共素材库资源。示例图表是明确标注的合成数据。

PPT-master 阶段方法改编来源为 Hugo He 的 hugohe3/ppt-master，固定提交 ecc52633e52b010b42cc74264500d5b8aadf170b（MIT）。上游入口、工作流和参考资料保存在 agent-skills/upstream/ppt-master，许可证与逐文件 SHA256 清单随附；各 ppt-* 的 provenance.json 标注改编来源与启用状态。未整体移植上游所有脚本。
