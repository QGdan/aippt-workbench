# Skill驱动接口

历史源码与已提交报告可查 [Git 历史](../../archive/HISTORY.md)；旧本地测试二进制已清理，本页历史路径不作为恢复或操作入口。

当前默认presentation@14；阶段分配与方法文件见[方法接入](lightweight-skills.md)。旧@6接口说明归档至1.1版历史（归档原路径：`archive/workbench-1.1.0-20261201/app/docs/skill-driven-agent.md`）。

## 执行层

DecisionDriver.decide(context, output_schema, directory)返回一个JSON决策。宿主负责缓存、状态及工具执行；更换驱动器不需改变文稿和编译器。

```json
{"reason":"按当前大纲制作", "action":{"tool":"invoke_skill","stageId":"production","skillRef":"ppt-upstream-author@3","action":{"tool":"create_deck","instruction":"保留大纲标题与顺序"}}}
```

工作流定义可选阶段及Skill版本，Skill定义已注册工具。每次实际调用记录stageId、skillRef和工具；生产方法不携带资料/大纲的整套流程。大纲接口独立使用内容方法。每页方法与输入冻结，成功页面和步骤复用；细节见[生成恢复](generation-recovery.md)。

## 外部方法包

运行配置的skillRegistry指向注册JSON，可含defaultWorkflow、workflows、skills；Skill目录的skill.json声明身份/工具，SKILL.md提供正文。方法必须匹配已注册工具参数；新增工具在agent/tools.py扩展，不在提示词中宣称未实现能力。示例和运行配置以runtime.example.json为准。

## 当前读取接口

GET /api/agent/workflows提供阶段索引；GET /api/agent/skills/ppt-upstream-author@3返回正文与来源。GET /api/state的execution以及GET /api/agent/runs/<id>/trace提供实际阶段、页面缓存、片段进度与调用记录。继续使用POST /api/agent/runs/<id>/control，body为action=resume、最新revision。项目路径前缀为/p/<id>。

阶段不是审批队列。普通任务自动制作；用户只在需求、大纲讨论和成稿修改时参与。

当前工作流声明productionProfile=ppt-master，启用上游原生制作及全稿看图重设计；其他工作流不会因版本号较大被强制切换策略。GET /api/design-library提供实际风格资源；create_deck/build_preview的当前实现会返回polishReport，trace展示真实检查与修改记录。

模板包和Agent方法独立：新增结构化模板只需资源清单和真实预览，不能扩大工具权限。模板的事实占位来自本次大纲，设计样稿不作为事实材料。资源详情见template-packs.md。
