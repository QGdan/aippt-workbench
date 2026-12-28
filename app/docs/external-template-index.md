# 外部模板预览索引

历史预览索引供图库与维护脚本读取，工作台设置已移除单独入口。用户从主导航进入[资源库](http://127.0.0.1:8080/#settings/resources/templates)，检索原件、替换页和已标记元素。索引不进入 Git 或源码包。原件在夸克，实际可编辑能力由取件后的对象声明决定。

按整套原件内容检索可打开 [PPT 资源库](http://127.0.0.1:8080/#settings/resources)。[三库索引](../../workflow/resource-library.md)独立保留原页和版本界限。商品预览的像素指纹只用于外部索引，不决定整稿分组。

## 夸克模板图库与外部索引

在[夸克模板图库](http://127.0.0.1:8080/#settings/quark)按用途、风格、原名或编号检索。选择“可用于制作”查看已有原版适配包，点击“获取预览图”只读取一张已匹配的图片。图库展示已清点的完整文稿目录，包括未缓存和缺图项。外部模板索引管理实际预览、视觉标签与制作包关联。图库仅读取本机已整理的最近快照，云端更名后应同步新位置。

`GET /api/quark-gallery` 接受 `q`、`topic`、`style`、`color`、`tone`、`mode`、`offset`，每页 24 条。状态可选 `cached`、`cloud`、`archived`、`shared`、`tagged`、`review`、`usable`、`uncertain`、`missing`、`native`、`noise`、`pending`、`purpose`、`bundle`、`suggestions`、`to-review`、`confirmed`、`deferred`、`rejected`、`stale`。`POST /api/quark-gallery/preview` 只接受本机文稿 ID，由后台查找唯一配图，校验字节数与图片后写入既有预览索引。真实网盘引用留在本机。已缓存时复用，失败不自动重发。相同图片指标准化后的像素哈希相同，不能认定两份文稿相同。

## 原件总览优先显示

`GET /api/quark-gallery?mode=overview` 列出已登记的完整总览。`mode=noise` 查询当前预览遮挡线索，`mode=original-noise` 查询旧图线索。`GET /api/quark-gallery/overview/<sha256>.jpg` 读取已登记的总览图，逐页裁切在浏览器内完成，不创建 25 份独立缓存。`--register` 仅影响本机主预览，见[导出工具](../../workflow/README.md#模板长图预览)。

## 配图对照与人工结论

- `POST /api/quark-gallery/material` 按资源和候选版本接收所选 PPTX 或图片。复核缓存独立于模型预览索引，文件仅在本机处理。
- `GET /api/quark-gallery/review/<sha256>.jpg` 读取已登记的复核图，返回前校验内容哈希。
- `POST /api/quark-gallery/review` 保存确认、排除、暂缓或撤销。冲突时先重新打开对照页。原始关系、归档状态与本地人工决定分别保存，重建与版本规则见[模板库设计](../../workflow/template-library-design.md#单条配图复核)。

## 原生图和核对队列

用“原生页与对象”对照已登记的内置图和单页高清图。`GET /api/quark-gallery/native/<sha256>.png` 只提供目录中已登记的图像。原生图与商品图分开保存；既有配图不会被替换。用“未归档文稿”查看各项原因。目录名或文件名匹配产生的补图线索只能供核对，不会出现在可下载配图里。详见[统一来源和队列](../../workflow/template-library-design.md)。

## 本地测量与模型标注

`setup-aippt.ps1` 安装 gallery 依赖组。OpenCV 仅定位二维码候选区域，不读取二维码内容。坐标以原预览宽高归一化，统计颜色和明暗时跳过命中的区域。缺少组件或检测失败时按整图统计，并在详情中说明。商标、水印与广告遮挡提示还会复用已有视觉标注，不能保证无漏检或误检。不会用生成图猜测被遮挡的原始页面。

`preview_profile.py` 在本机取样缓存图。按色相及中性色分组，展示占比达到 2.5% 的色系和各自最常见色段的平均色值。灰度不低于 180 的亮部或低于 96 的暗部占至少 55% 时，分别显示偏亮或偏暗，其余为明暗混合。长宽比达 3、短边低于 640 像素或灰度第 95 与第 5 百分位之差低于 55 时提示复核。标准用于提示查看缩略图，不衡量模板质量。

本地测量存入 `preview_profiles`，按预览哈希、算法修订、文件修改时间和大小复用。模型输出单独保存在 `labels`。图库的色系筛选只依据像素测量，关键词还会检索模型标注中的场景、风格、色名、版式和密度。新建预览标注任务每张图不自动重试，未改写已有任务的冻结设置。

## 数据与处理

- 索引库位于运行状态目录下的`template-index/index.sqlite3`，与具体文稿分开。预览缩略图和任务收据保存在本机运行目录，不进入源码。
- 依据文件名、同级目录将PPT与预览图关联；多份PPT可能对应同一预览时保留候选，不猜测匹配。原文件不移动、不改名。
- 图片按标准化像素哈希去重，相同预览共享一次视觉标注。改变图片会产生新哈希；这里只识别相同图像，不宣称完成换色模板或近似模板去重。
- 主模型实际查看预览，输出场景、风格、配色、页型、密度、设计描述及判断限制。标签不用于判断母版、动画、授权或原生可编辑性。
- 私有预览清单由维护脚本分批导入。历史标注任务继续保留，默认制作列表不显示这些记录。
- 云端已标注的清单可携带`labels`、`labelModel`和`previewHash`。预览支持HTTPS地址，浏览时按需传输；失效链接需要源连接刷新。索引不会自动下载对应PPT。

## 清单格式

JSON数组、含`entries`数组的JSON，或每行一条记录的JSONL：

```json
{"title":"季度汇报","pptRef":"quark:PPT_FID","previewRef":"quark:IMAGE_FID","previewUrl":"https://example.com/preview.jpg","source":"quark","folder":"PARENT_FID"}
```

`previewFile`可引用运行处理节点可访问的本地图片；跨机器导出时可换为压缩JPEG的`previewData`（base64）。`previewUrl`应为可访问的HTTPS图片地址，网盘查看页不等同于图片地址。需要云端预处理时，运行节点负责取得预览和生成清单，用户电脑不需要保存100GB原件。

## 离线清单与预览导入

需要盘点 PPT 原件时，先按[夸克原件目录方案](../../workflow/template-library-design.md)运行 `python -B -X utf8 workflow/catalog-quark-templates.py "检索结果.jsonl"`，或传入完整的目录清点记录。它保留无配图的 `.ppt` 和 `.pptx`，离线建立私有快照，不修改本页的工作台预览索引。下列 `prepare-template-index.py` 仅生成图片配对记录，文稿数量不能用配对数推算。

```powershell
# 在保存预览及文件清单的处理节点运行；只枚举PPT路径，不打开PPT原件。
python workflow/prepare-template-index.py --directory EXTERNAL_DIRECTORY --out manifest.jsonl
# 处理官方CLI完整browse/search产物，保留真实FID和父目录关系。
python workflow/prepare-template-index.py --quark-artifact browse-result.jsonl --out manifest.jsonl
# 跨机器传递预览时压缩嵌入；这里只传图片，不嵌入PPT。
python workflow/prepare-template-index.py --directory EXTERNAL_DIRECTORY --embed-previews --out manifest.jsonl
# 只将清单导入本机 8080，不提交图片标注任务。
python workflow/process-template-index.py import --manifest manifest.jsonl
```

导入清单和提交视觉标注是两个独立动作。`process-template-index.py label` 会连续处理查询命中的待标注预览，使用真实模型并产生用量。仅在明确授权相应范围后使用。工作台地址可以指向处理节点自己的本机服务，脚本不绕过工作台的本机请求限制。云端节点的部署、访问保护和资源费用需要按实际环境配置，当前没有自动创建云服务器。

## API

| 接口 | 行为 |
| --- | --- |
| `GET /api/template-index?q=关键词&offset=0&limit=24&status=all` | 分页索引与标签检索；status可选pending或tagged |
| `POST /api/template-index/import` | 导入`entries`；只更新索引和缩略图 |
| `POST /api/template-analyze` | 提交`ids`，返回持久化任务；复用网页模型 |
| `GET /api/template-index/<id>/preview` | 获取已登记的小预览 |

## 夸克接入边界

官方Skill/CLI负责OAuth、目录搜索与预览访问，不提取浏览器Cookie。当前用户指定范围为网盘的`ppt`文件夹；先定位其真实目录FID，再在该范围内取得完整清单。客户端存在不代表账号已授权，官方CLI支持也不代表所有文件都返回可直接使用的图片地址。预览在压缩包内时，需要单独验证其访问方式。

授权存储留在官方客户端，由客户端管理；项目不读取或复制Token文件。官方Skill是个人工具，平台运行时的五阶段Skill仍独立管理，不把个人Skill安装状态当作服务端已连接状态。

2026-12-15 本机用官方 CLI 1.0.26 和 Windows 原生 Node 完成授权并进入 `ppt` 目录。Windows原生CLI实际提供download命令与--output-dir，文档中的read-file在此版本不可用；预览同步工具使用实际支持的命令，仅取得预览，不读取PPT。官方个人Skill与平台五阶段Skill分别管理；项目不模拟其他Agent身份，不读取或复制官方授权文件。

## 与制作链路的关系

内置已适配包仍由模板库选择并实际制作。自动选型先按需求检索少量候选，再冻结候选原型和总览；不将整个外部资源库装进模型上下文。外部索引当前提供检索和视觉标注，其原生页型适配需在拿到真实资源后进行；不会把外部PPT直接当作现有结构包调用。

## 已授权目录的增量处理

在官方Skill安装检查成功、账号已授权，并取得指定资源根目录的完整browse产物后执行。`--session-input`传用户原始请求；路径参数引用官方返回的真实文件，不自行构造网盘FID。

```powershell
# 只读取目录元数据。每次默认25个子目录，重复命令继续，--max-folders 0只导出已有断点。
python workflow/inventory-quark-templates.py --seed-artifact ROOT_BROWSE.jsonl --session-input "用户原始请求"
# 按已有配对读取小批预览，重复运行跳过已有缓存；不读取任何PPT。
python workflow/sync-quark-previews.py --manifest .aippt/quark-client/template-inventory/manifest.jsonl --session-input "用户原始请求" --limit 20
# 仅导入已同步的配图。
python workflow/process-template-index.py import --manifest .aippt/quark-client/preview-sync/manifest.jsonl
```

目录签名与文件签名变化时，使用稳定身份比较，调用官方客户端仍保留完整引用。旧预览配对工具只在同目录匹配。当前图库额外支持下级预览目录和同套平行目录。参考[原件目录方案](../../workflow/template-library-design.md#本地整理入口)。

截至 2026-12-16，图库记录 6,501 份文稿和 4,654 组配图，其中 4,077 组已按用途归档。33 份夸克文稿有本机缓存，另有 3 条项目样稿。外部索引合计 36 条资源、31 张独立预览和 11 条标签记录，覆盖 12 条已标注资源。夸克图库中 9 份带视觉标签，其余 3 份为项目样稿。其中 1.22.2 新增一张真实标注。

## 关联可制作资源

清单可以携带`templatePackId`，指向已发布的内置或本机私有制作包。索引查询根据包是否实际可用返回`adapted`及名称，网页可将该选择带回当前大纲。未关联、包未发布或资源已移除时仍按视觉参考展示。关联导入复用已有预览和标签，不启动批量标注。

### 历史索引记录

以下按当时版本保留。当前制作范围见[制作包说明](template-packs.md#三个可用原版包)。

1.12.1核对运行索引：17份资源、11份已标注、16张独立预览，不代表完整网盘清单。关联制作包返回模板模式与supportedDrivers；原版包按 supportedDrivers 决定兼容驱动，旧绿金支持studio，蓝金内容适配支持Codex，界面明确提示切换后使用。详见[项目审核](../../workflow/first-draft-quality-plan.md)。

1.14.0仅关联并适配blue-gold-sail这一条已有资源，条目/标注数量保持，全库扫描和标注暂停。该包支持Codex原版内容适配；旧绿金仍为原有驱动填字。能力与回执见[原版适配](original-template-adaptation.md)。
