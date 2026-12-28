# 历史入口

本目录保留历史发行与运行兼容所需的退役资源。历史源码和已提交报告从 Git 恢复，见 [HISTORY.md](HISTORY.md)；不复制研究压缩包或重复发行包，不递归生成或同步正文 README 索引。

## 2026-12-23：工作流版本分界（原位历史登记）

运行平台仍为 1.22.7。新任务默认只走 [presentation@26](../app/agent-skills/workflows/presentation-v26.json)，设计/制作均为 @13；[旧 @25](../app/agent-skills/workflows/presentation-v25.json) 与两个 @12 定义原位保留，供历史任务按冻结修订回读，不是默认入口，也不将旧定义覆盖成新正文。旧临时 8081 已[停止待机](../tmp/qinglan-p06-original-run-recovery-20261223T1517Z/retired-standby.json)，不是交付入口。真实 P06 使用 8080；[首稿与视觉退回记录](../workflow/native-template-adaptation.md#qinglan-p06-live-26-20261223)。本次仅作版本和退役状态标记，未删除项目、既有成品、Git 工作树、冻结依赖或运行取证材料。

## 退役 SVG 模板镜像

[退役 SVG 模板归档](retired-svg-templates/README.md)按原工作区相对路径保存四包（`business-review`、`product-proposal`、`research-defense`、`editorial-story`）：

- `app/template-packs/<四包>/`：清单、SVG 原型及随包素材。
- `app/web/template-library/<四包>/`：已发布的 PPTX、实际页图、总览和预览清单。
- `workflow/`：原 `build-template-packs.py` 与 `editorial_narrative.py` 样本脚本。

1.21.8 是宿主路径兼容补丁，默认 `presentation@23` 不变。旧任务 URL 维持，宿主从归档读取历史已发布资产；四包和旧样张下载继续退出现行新任务入口。归档内部文档与脚本由主线程维护，不纳入 app/workflow 正文索引维护；本入口不宣称样本脚本可从现行目录直接执行。

1.21.8 正式 8080 六项 GET 与 Edge 浏览器核对通过（蓝金原版可见、退役编辑叙事不可选、历史 `09.jpg` 正常显示）；四套旧预览与 PPTX 共 48 个 HTTP 资源逐个比对，哈希均与归档文件一致。116 个原始文件在移动时校验哈希，随后仅维护 README 与历史脚本定位；移动时校验不表示这些维护后的文件仍逐字节不变。完整运行身份、指纹及范围见[本版验收](../workflow/audit-resolution-1.21.md#acceptance-1-21-8)。1.21.7 已验证成果、历史任务与冻结方法保持原版本。

## 保留的历史发行

2026-12-05，将原 dist 中唯一成品 `aippt-workbench-1.21.0/` 移至 `releases/aippt-workbench-1.21.0/`。原 ZIP、manifest 与验包收据的大小和 SHA256 不变，没有复制或重新压缩；仅通过当时隔离发行核对，不代表当前源码发行或主入口验收。详细哈希见[历史归档记录](../workflow/audit-resolution-1.21.md#follow-up-1-21-6)。

历史成品和 `local-evidence/` 中的退役资源迁移哈希只保留在本机。迁移哈希描述当时文件，后续说明维护可能改变文件内容。当前发行状态见 [dist](../dist/README.md)。用户资料与私有模板在各自运行目录保留。
