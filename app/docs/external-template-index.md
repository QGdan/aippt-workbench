# 外部模板预览索引

设置 → 外部模板索引用于检索大量模板的视觉参考。PPT原件可以继续留在夸克网盘，索引不进入Git或源码包。当前实现不会把预览图直接宣称为可编辑制作模板。

## 数据与处理

- 索引库位于运行状态目录下的`template-index/index.sqlite3`，与具体文稿分开。预览缩略图和任务收据保存在本机运行目录，不进入源码。
- 依据文件名、同级目录将PPT与预览图关联；多份PPT可能对应同一预览时保留候选，不猜测匹配。原文件不移动、不改名。
- 图片按标准化像素哈希去重，相同预览共享一次视觉标注。改变图片会产生新哈希；这里只识别相同图像，不宣称完成换色模板或近似模板去重。
- 主模型实际查看预览，输出场景、风格、配色、页型、密度、设计描述及判断限制。标签不用于判断母版、动画、授权或原生可编辑性。
- 界面分页检索，标签可以点击组合检索；大JSONL清单分批读取。缓存和已标注结果可复用，失败任务在生成记录继续。
- 云端已标注的清单可携带`labels`、`labelModel`和`previewHash`。预览支持HTTPS地址，浏览时按需传输；失效链接需要源连接刷新。索引不会自动下载对应PPT。

## 清单格式

JSON数组、含`entries`数组的JSON，或每行一条记录的JSONL：

```json
{"title":"季度汇报","pptRef":"quark:PPT_FID","previewRef":"quark:IMAGE_FID","previewUrl":"https://example.com/preview.jpg","source":"quark","folder":"PARENT_FID"}
```

`previewFile`可引用运行处理节点可访问的本地图片；跨机器导出时可换为压缩JPEG的`previewData`（base64）。`previewUrl`应为可访问的HTTPS图片地址，网盘查看页不等同于图片地址。需要云端预处理时，运行节点负责取得预览和生成清单，用户电脑不需要保存100GB原件。

## 预处理入口

```powershell
# 在保存预览及文件清单的处理节点运行；只枚举PPT路径，不打开PPT原件。
python workflow/prepare-template-index.py --directory EXTERNAL_DIRECTORY --out manifest.jsonl
# 处理官方CLI完整browse/search产物，保留真实FID和父目录关系。
python workflow/prepare-template-index.py --quark-artifact browse-result.jsonl --out manifest.jsonl
# 跨机器传递预览时压缩嵌入；这里只传图片，不嵌入PPT。
python workflow/prepare-template-index.py --directory EXTERNAL_DIRECTORY --embed-previews --out manifest.jsonl
# 使用已有工作台连接导入和批量标注；脚本不读取模型凭据。
python workflow/process-template-index.py import --manifest manifest.jsonl
python workflow/process-template-index.py label --query 商务 --journal tmp/business-preview-labels.json
```

批量标注实际调用工作台配置的主模型，按图片产生用量；已完成图片不重复请求。工作台地址可以指向处理节点自己的本机服务，脚本不绕过工作台的本机请求限制。云端节点的部署、访问保护和资源费用需要按实际环境配置，当前没有自动创建云服务器。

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

已安装官方CLI 1.0.26并通过Windows原生Node完成官方网页授权，已进入确认的ppt目录。Windows原生CLI实际提供download命令与--output-dir，文档中的read-file在此版本不可用；预览同步工具使用实际支持的命令，仅取得预览，不读取PPT。官方个人Skill与平台五阶段Skill分别管理；项目不模拟其他Agent身份，不读取或复制官方授权文件。

## 与制作链路的关系

内置已适配包仍由模板库选择并实际制作。自动选型先按需求检索少量候选，再冻结候选原型和总览；不将整个外部资源库装进模型上下文。外部索引当前提供检索和视觉标注，其原生页型适配需在拿到真实资源后进行；不会把外部PPT直接当作现有结构包调用。

## 已授权目录的增量处理

在官方Skill安装检查成功、账号已授权，并取得指定资源根目录的完整browse产物后执行。`--session-input`传用户原始请求；路径参数引用官方返回的真实文件，不自行构造网盘FID。

```powershell
# 只读取目录元数据。每次默认25个子目录，重复命令继续，--max-folders 0只导出已有断点。
python workflow/inventory-quark-templates.py --seed-artifact ROOT_BROWSE.jsonl --session-input "用户原始请求"
# 按已有配对读取小批预览，重复运行跳过已有缓存；不读取任何PPT。
python workflow/sync-quark-previews.py --manifest .aippt/quark-client/template-inventory/manifest.jsonl --session-input "用户原始请求" --limit 20
# 导入后由网页当前连接生成标签；只标注需要的范围。
python workflow/process-template-index.py import --manifest .aippt/quark-client/preview-sync/manifest.jsonl
python workflow/process-template-index.py label --query 工作汇报 --journal .aippt/quark-client/labels.json
```

目录签名与文件签名变化时，使用稳定身份比较，调用官方客户端仍保留完整引用。当前只按同目录名称精确配对，多个候选不自动决定；独立预览文件夹的跨目录对应关系及压缩包尚待系统整理，图片数不等于模板数。上述个人工具脚本不创建云服务器，也不代表网页可直接控制已登录的桌面客户端。

当前保留索引17份资源、11份标注和16张独立预览，以及两套私有原版制作包。全库扫描与标注继续暂停。本轮已清除旧网盘扫描清单、目录断点和临时下载；上面的维护命令用于将来按需重新生成清单，不表示旧断点仍存在。官方账号配置留在独立安装的客户端，项目仅保留会话ID。

## 关联可制作资源

清单可以携带`templatePackId`，指向已发布的内置或本机私有制作包。索引查询根据包是否实际可用返回`adapted`及名称，网页可将该选择带回当前大纲。未关联、包未发布或资源已移除时仍按视觉参考展示。关联导入复用已有预览和标签，不启动批量标注。

1.12.1核对运行索引：17份资源、11份已标注、16张独立预览，不代表完整网盘清单。关联制作包返回模板模式与supportedDrivers；原版包按 supportedDrivers 决定兼容驱动，旧绿金支持studio，蓝金内容适配支持Codex，界面明确提示切换后使用。详见[项目审核](../../workflow/first-draft-quality-plan.md)。

1.14.0仅关联并适配blue-gold-sail这一条已有资源，条目/标注数量保持，全库扫描和标注暂停。该包支持Codex原版内容适配；旧绿金仍为原有驱动填字。能力与回执见[原版适配](original-template-adaptation.md)。
