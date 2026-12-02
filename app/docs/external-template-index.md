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

本次已安装官方CLI 1.0.26并通过Windows原生Node完成官方网页授权；定位ppt目录时搜索返回0项，实际资源范围仍待核对；WSL子进程不能识别当前Codex环境，因此当前连接使用原生Node。可用`workflow/quark-client.py --session-input "在ppt这个文件夹里面" search --keyword ppt --search-type dir --stdout-only`发起限定目录定位；未授权时须先通过官方login完成OAuth。脚本不模拟其他Agent身份。官方个人Skill可在下轮对话发现，平台外部索引不依赖它才能启动。

## 与制作链路的关系

内置已适配包仍由模板库选择并实际制作。自动选型先按需求检索少量候选，再冻结候选原型和总览；不将整个外部资源库装进模型上下文。外部索引当前提供检索和视觉标注，其原生页型适配需在拿到真实资源后进行；不会把外部PPT直接当作现有结构包调用。
