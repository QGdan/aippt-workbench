# PPT 双库标注工作台 v1 · 总控 SOP

**快照 2 已完成并封存。** Dot 已交付 4,360 份、117,450 页的历史标记以及收尾修正。[资源库](http://127.0.0.1:8080/#settings/resources/templates)显示正式库的保留稿与修正后标记。重建读取 `runs/snapshot2-v1/stage.sqlite3`、最终完整导出和 `closeout-derived/`，不会重新派工。可由完整包还原的重叠分批导出在 `archive/snapshot2-v1-partial-exports/` 留有回执与复原索引。落选稿独立工位文件按原相对路径归入 `archive/snapshot2-v1-duplicates/work/`。命令与边界见[三库维护](../workflow/resource-library.md#复核与归档)。

下文保留快照 2 当时的预检、派发和验收方法，供追溯历史工单使用。

- 工作者直接读 [AGENT.md](AGENT.md)。总控用本页；字段见 [FIELD-GUIDE.md](FIELD-GUIDE.md)，机器契约在 [schemas/](schemas/)，[examples/](examples/) 两个文件全是合成示例，身份全零，不能提交到真实运行。
- 依据：[已同意的详细计划](../PPT模板库与页替换库_总览优先批量标注计划_20261223.md)、[双库规范“资源标签”](../workflow/template-library-design.md)、[生成器 layout/overview](../workflow/export-template-overviews.py)。本工具的字符串枚举、运行状态、分片粒度是**新暂存约定**，不是冒充现有生产 schema。
- 环境：本机已实测 Python 3.12、Pillow、Pydantic 2；SQLite 和余下功能来自标准库。不必装包或联网。要求本机 NTFS/支持原子硬链接的目录；同一台机器共用一个运行目录。不要把暂存 SQLite 放在同步网盘/SMB，也不要让每个工位各复制一个库再抢任务。

## 1　总控预检（不领取、不标注）

```powershell
Set-Location 'C:\Users\郭卓然\Desktop\PPT\annotation-workflow'
python -B -X utf8 annotate.py status
python -B -X utf8 annotate.py verify
python -B -X utf8 annotate.py list --cohort pilot6 --limit 6
python -B -X utf8 -m unittest -v test_contract
```

运行默认 `snapshot2-v1` 已经冻结，可直接复用。`verify` 以**当前正式目录中的主资源**逐套逐页独立对账；不是肉眼语义验收。需要重新核对全部 JPEG 字节时可执行 `python -B -X utf8 annotate.py freeze --snapshot 2`。同名+同内容只验证，不清空进度；不同清单、schema 或验证层级报错。新版本必须另起，例如 `python -B -X utf8 annotate.py --run snapshot2-v2 freeze --snapshot 2`。单独的 `--metadata-only` 只核映射、尺寸与大小，必须用不同 run，**不能领取或提交**。

真实冻结：4,360 套（4,204 PPTX、156 PPT），4,369 张正式总览、117,450 个原始页，8,030,231,095 字节已逐张 SHA-256；无漏页、重页、错套。工作集指纹 `97ac58f0522656ffa91376520fb0e35d0065e83a09724399bbe5926db1baeba0`。`dedup_exclusions` 的旧别名在主资源的 `alias_resource_ids` 留溯源，不派重单；不把别名的许可合并进主源。这个范围不代表 5,626 套全部有正式图。冻结和验证收据：[真图与覆盖](receipts/coverage-and-crops.json)、[隔离契约测试](receipts/contract-tests.txt)。

**实际裁图布局已经核过，不靠猜。** 生成器默认内容宽约 2,048 px，外边距 24、间隔 16，首段第一行单张大封面；第二行起每行最多三页，左→右、上→下。对于 9 个续段，**第一行就是普通三栏**，不是第二次封面。4,369 段均符合本快照三列几何；末行可不满。计算始终读取 `rendered_overviews.sheets[i].first + boxes[j]`，按 `published_sheets.position/hash`、首图发布记录和 JPEG 实像素尺寸复核，不把这套常数用来补缺失框。所有像素框为**整段图上左上角起算的 [x,y,w,h]**；原页从 1 编号。例：Q3187AE20E5 原 208 在段1末行、209 在段2首行、210 同排第二格。图片无商品页二维码干扰，无需人为抹除；原版含的水印、素材文字仍属画面，不是商用证明。二维码探测不是本流程的前置条件。

## 2　批准后的派工与执行顺序

| 原派工波次 | 实际清单 | 允许的动作和出门标准 |
|---|---:|---|
| 校准 `pilot6` | 6 套 | 以同套同页做 A（整段图）/B（4–6 个原尺寸裁片）的配对试读，单设两份方法记录/盲审真值。先比较可见细节、费用和人工分钟，再确定每类页是否需裁片。 |
| 盲验 `blind18` | 18 套 | 冻结词表，独立检查之前未见过的样本；共同构成四个页数档 6/10/4/4 的24套试点。真实分配清单在 shards.jsonl，不随 worker 启动顺序变化。 |
| 金丝雀 `canary100` | 100 套 | 先 2 个工位；覆盖率、质量与预算均合格再追加下一波。 |
| 稳定 `remainder` | 4,236 套 | 每个发布审查批 ≤250 套，2个工位起、稳定后最多4个。429 个**领取小分片**总和覆盖上述四个队列，每片 ≤12 套且目标 ≤300 页；6份超过300页的大稿单独成片。一个模板是一个工单；不按图片张数拆散模板。 |

一次只派批准的 cohort / shard，**不要让代理无限循环取任务**。精确核内容、人数、终止信号、费用上限再发。A/B 两工位不能抢同一真实工单来写两份异文；用单独 pilot 运行名各冻结相同快照（同 schema 时得到同 manifest），各写自己的结果，抽取同一组页盲比，选定以后才进入一份主暂存运行。也可令第二位只做独立离线盲评分，不提交主表。费用只按合格每百页的实测单价，未实际跑不报预算金额；21,516 是按每套每6页一次的估算，不是硬下限。

总部可复制给各人：[AGENT.md](AGENT.md)。指定唯一 worker ID（如 `wave1-a01`）、cohort 或 shard、实际方法版本（给定模型名+提示词版本/人工复核版本）、允许的套数。工单台账只锁**整套**；分片是工作清单，不是跨多套大锁。不同 worker 同抢一套不会重复领；同 worker 每次只持一个。只在个人 `work/<worker>/drafts/`编辑草稿，不直接改 SQLite、冻结 JSONL、他人文件或原图。每人独立终端，以 UTF-8 JSONL 提交。

## 3　暂存、交接与验收

- 每组页可立即 `validate` 后 `submit`，是一笔事务：其中一行错全包回滚。相同源／原页／内容重复投递只记 identical；同页异文拒绝覆盖。合法纠正可 `submit --replace <progress中该行旧SHA> --reason <原因>`，一次一行、只在该套封存前；保留旧内容、操作者及原因。两次 SHA 不同不可静默“最新覆盖”。JSON 行内重复字段、未知字段、空模板、非法状态、错页错套、错照片 SHA/框、未凭原件宣称原生等均阻断。
- `progress --source <完整SHA>` 列出当前持有人、不含私有 token、缺哪页、是否缺套级、旧行 SHA。中断时以同 worker `claim` 返原 token；若原人离开，不超时抢锁。总控确认停止原工位后，用 `handoff --worker <旧ID> --token <旧token> --to <新ID> --method <方法版本>` 移交，旧凭条失效、已暂存页保留。不同 worker ID 不是 OS 权限隔离，不把 token 发其他人或写公共聊天。
- `finish` 需要同套全部原页（含不可判行）+ 一条套记录。套级视觉需首、代表内页、尾页证据；职责覆盖由脚本从所有页的 primary role 聚合，非人工估算。**封存只表示完整待审，不表示标注正确、原生可用、商业授权或可发布。**
- `python -B -X utf8 annotate.py export` 从同一 SQLite 读事务导出已封存部分；`export --require-all` 对未齐全库直接拒绝。写入不可变 `runs/<run>/exports/<内容摘要>/`：`families.jsonl / pages.jsonl / native-queue.jsonl / review-queue.jsonl / audit-events.jsonl / receipt.json`。收据列出各文件 SHA、“partial”和 `production_approved=false`。重复导出同指纹；未封存工单不会混进已封存包。导出的套级 `provenance/pageRoleCoverage` 为程序派生；逐页 `source_sha256/resource_id/source_page/evidence`即来源定位。
- 真图审核**另做**，不拿 schema 通过当识别正确。对未知、异常、原件需求、旧 .ppt 样本全复核；普通样本每批抽 ≥5% 套且≥5套（不足5全取），每套首尾和≥2内页（不足则全页），另外随机抽至少 `max(30,ceil(本批页数×2%))` 页（不足全取），含高置信样本。登记独立 reviewer、角色金标准、支撑证据、误差、用时及复核图，不向盲审者提前展示模型答案。错套/错页/伪造证据/冒称原生或权益容忍 0；ID映射和原页到场 100%；首要职责正确率 ≥90%，关键可见断言证据支持率 ≥95%；明确报告不可判率/分母，对确实无法判定单列，不允许靠大量“未知”虚高达标。发生系统性错位、某类密集页识别普遍失败或费用达限，暂停新批、隔离并重审对应版本。必要时另起修订 run，保持封存历史不变。
- 未验证原生：只排队，不下载。P0 实际将用于替换/跨套/可制作 → 同源同页本机原件/可信对象树优先；缺则另行申请指定原件。P1 重要视觉字段不清楚 → 同源现成高清页优先，缺再排。P2 校准可抽最多3套×2页，本机优先，云端首次最多2个唯一源，且需另行批准。缺段先找同 SHA 缓存/正式总览，而非整份 PPT。授权须权属证据，打开原件也不代表能商用。原生审核/许可台账、生产迁移、模型计费器不在此工具内。

## 4　复现证据与边界

```powershell
python -B -X utf8 annotate.py crop --worker geometry-check --source Q6C613ED825 --pages 1,2,3,4,9
python -B -X utf8 annotate.py crop --worker geometry-check --source Q3187AE20E5 --pages 208,209,210,288
python -B -X utf8 check_delivery.py
```

这两次裁切没有领任务，不能写正式标注。核对：9 张 PNG 的每个 RGB 像素等于对应 JPEG 原框；另人工实看蓝金封面、P9 和长稿 P208/209，确认没有裁入邻页、续段 P209 不是封面。某页文字自身声称 Editable 也不是原生证据。归档基线时 `jobs_claimed / families_sealed / family_labels_staged / page_labels_staged` 全为 0。冻结清单只说明图与页号的可查性；真正标签质量、效率、价格和放大后能否读轴字必须在将来的试点实测。
