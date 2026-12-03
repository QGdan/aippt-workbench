# schemas

<!-- directory-inventory -->

## 目录、版本与调用

`app/schemas` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。

产品版本统一读取 [pyproject.toml](../pyproject.toml)；本目录不另设产品版本。工作流与 Skill 修订独立管理。

| 文件 / 目录 | 作用 |
| --- | --- |
| [Appearance.schema.json](Appearance.schema.json) | Appearance |
| [AssetManifest.schema.json](AssetManifest.schema.json) | AssetManifest |
| [AssetPlan.schema.json](AssetPlan.schema.json) | AssetPlan |
| [Brief.schema.json](Brief.schema.json) | Brief |
| [BuildManifest.schema.json](BuildManifest.schema.json) | BuildManifest |
| [CapabilityTest.schema.json](CapabilityTest.schema.json) | CapabilityTest |
| [ClaimLedger.schema.json](ClaimLedger.schema.json) | ClaimLedger |
| [CondensedNotes.schema.json](CondensedNotes.schema.json) | CondensedNotes |
| [ConversationAnswer.schema.json](ConversationAnswer.schema.json) | ConversationAnswer |
| [ConversationContext.schema.json](ConversationContext.schema.json) | ConversationContext |
| [ConversationDecision.schema.json](ConversationDecision.schema.json) | ConversationDecision |
| [ConversationRound.schema.json](ConversationRound.schema.json) | ConversationRound |
| [ConversationSkillDecision.schema.json](ConversationSkillDecision.schema.json) | ConversationSkillDecision |
| [ConversationSkillInvocation.schema.json](ConversationSkillInvocation.schema.json) | ConversationSkillInvocation |
| [DataSelections.schema.json](DataSelections.schema.json) | DataSelections |
| [Decision.schema.json](Decision.schema.json) | Decision |
| [DeckSpec.schema.json](DeckSpec.schema.json) | DeckSpec |
| [DiagnosticRequest.schema.json](DiagnosticRequest.schema.json) | DiagnosticRequest |
| [DocIR.schema.json](DocIR.schema.json) | DocIR |
| [DraftContent.schema.json](DraftContent.schema.json) | DraftContent |
| [DraftPage.schema.json](DraftPage.schema.json) | DraftPage |
| [ExportDecision.schema.json](ExportDecision.schema.json) | ExportDecision |
| [ExportSkillDecision.schema.json](ExportSkillDecision.schema.json) | ExportSkillDecision |
| [ExportSkillInvocation.schema.json](ExportSkillInvocation.schema.json) | ExportSkillInvocation |
| [GoalRequest.schema.json](GoalRequest.schema.json) | GoalRequest |
| [ImageDecision.schema.json](ImageDecision.schema.json) | ImageDecision |
| [ImageModelConfig.schema.json](ImageModelConfig.schema.json) | ImageModelConfig |
| [ImageSkillDecision.schema.json](ImageSkillDecision.schema.json) | ImageSkillDecision |
| [ImageSkillInvocation.schema.json](ImageSkillInvocation.schema.json) | ImageSkillInvocation |
| [InspectionDecision.schema.json](InspectionDecision.schema.json) | InspectionDecision |
| [InspectionSkillDecision.schema.json](InspectionSkillDecision.schema.json) | InspectionSkillDecision |
| [InspectionSkillInvocation.schema.json](InspectionSkillInvocation.schema.json) | InspectionSkillInvocation |
| [LayoutCatalog.schema.json](LayoutCatalog.schema.json) | LayoutCatalog |
| [LayoutContent.schema.json](LayoutContent.schema.json) | LayoutContent |
| [MaterialDigest.schema.json](MaterialDigest.schema.json) | MaterialDigest |
| [MemoryItem.schema.json](MemoryItem.schema.json) | MemoryItem |
| [OfficeSource.schema.json](OfficeSource.schema.json) | OfficeSource |
| [Outline.schema.json](Outline.schema.json) | Outline |
| [OutlineChatRequest.schema.json](OutlineChatRequest.schema.json) | OutlineChatRequest |
| [OutlineGenerateRequest.schema.json](OutlineGenerateRequest.schema.json) | OutlineGenerateRequest |
| [OutlineResponse.schema.json](OutlineResponse.schema.json) | OutlineResponse |
| [OutlineSaveRequest.schema.json](OutlineSaveRequest.schema.json) | OutlineSaveRequest |
| [OutlineSnapshot.schema.json](OutlineSnapshot.schema.json) | OutlineSnapshot |
| [PdfSelection.schema.json](PdfSelection.schema.json) | PdfSelection |
| [PipelineInput.schema.json](PipelineInput.schema.json) | PipelineInput |
| [PlanningInput.schema.json](PlanningInput.schema.json) | PlanningInput |
| [Project.schema.json](Project.schema.json) | Project |
| [ProjectMemory.schema.json](ProjectMemory.schema.json) | ProjectMemory |
| [ProviderConfig.schema.json](ProviderConfig.schema.json) | ProviderConfig |
| [QualityCheck.schema.json](QualityCheck.schema.json) | QualityCheck |
| [QualityIssue.schema.json](QualityIssue.schema.json) | QualityIssue |
| [QualityReport.schema.json](QualityReport.schema.json) | QualityReport |
| [ReadingNotes.schema.json](ReadingNotes.schema.json) | ReadingNotes |
| [RevisionPatch.schema.json](RevisionPatch.schema.json) | RevisionPatch |
| [SavedTask.schema.json](SavedTask.schema.json) | SavedTask |
| [SavedTaskEvent.schema.json](SavedTaskEvent.schema.json) | SavedTaskEvent |
| [SkillBundle.schema.json](SkillBundle.schema.json) | SkillBundle |
| [SkillDecision.schema.json](SkillDecision.schema.json) | SkillDecision |
| [SkillInvocation.schema.json](SkillInvocation.schema.json) | SkillInvocation |
| [SkillSpec.schema.json](SkillSpec.schema.json) | SkillSpec |
| [SourceRef.schema.json](SourceRef.schema.json) | SourceRef |
| [TaskControl.schema.json](TaskControl.schema.json) | TaskControl |
| [TaskExtend.schema.json](TaskExtend.schema.json) | TaskExtend |
| [TaskFollowup.schema.json](TaskFollowup.schema.json) | TaskFollowup |
| [TaskRebase.schema.json](TaskRebase.schema.json) | TaskRebase |
| [TaskReply.schema.json](TaskReply.schema.json) | TaskReply |
| [TemplateLabels.schema.json](TemplateLabels.schema.json) | TemplateLabels |
| [ThemeSpec.schema.json](ThemeSpec.schema.json) | ThemeSpec |
| [VisualDecision.schema.json](VisualDecision.schema.json) | VisualDecision |
| [VisualIssue.schema.json](VisualIssue.schema.json) | VisualIssue |
| [VisualOpinion.schema.json](VisualOpinion.schema.json) | VisualOpinion |
| [VisualSkillDecision.schema.json](VisualSkillDecision.schema.json) | VisualSkillDecision |
| [VisualSkillInvocation.schema.json](VisualSkillInvocation.schema.json) | VisualSkillInvocation |
| [WorkflowSpec.schema.json](WorkflowSpec.schema.json) | WorkflowSpec |
| [WorkflowStage.schema.json](WorkflowStage.schema.json) | WorkflowStage |

修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。

<!-- /directory-inventory -->
