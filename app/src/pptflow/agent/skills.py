"""Versioned workflow/skill contracts and dispatch over registered product tools."""
from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..contracts import Id, Model
from ..runtime import APP, read_json
from .tools import Ask, Finish, ToolCall, InspectionToolCall, ExportToolCall, ImageToolCall, ConversationToolCall, VisualToolCall, ToolName, tool_catalog

VersionRef = Annotated[str, Field(pattern=r'^[A-Za-z][A-Za-z0-9_.-]*@[1-9][0-9]*$')]


class SkillSpec(Model):
    schemaVersion: Literal[1] = 1
    skillId: Id
    revision: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=600)
    instructions: str = Field(min_length=1, max_length=64000)
    tools: list[ToolName] = Field(min_length=1, max_length=16)
    mcpTools: list[str] | None = Field(default=None, exclude_if=lambda value:value is None)

    @property
    def ref(self):
        return f'{self.skillId}@{self.revision}'

    @model_validator(mode='after')
    def unique_tools(self):
        if len(self.tools) != len(set(self.tools)):
            raise ValueError('skill 工具不能重复')
        return self


class WorkflowStage(Model):
    stageId: Id
    goal: str = Field(min_length=1, max_length=1200)
    skills: list[VersionRef] = Field(min_length=1, max_length=12)


class WorkflowSpec(Model):
    schemaVersion: Literal[1] = 1
    workflowId: Id
    revision: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=120)
    guidance: str = Field(min_length=1, max_length=4000)
    productionInstructions: str = Field(default='',max_length=6000,exclude_if=lambda value:not value)
    productionProfile: Literal['standard','visual-studio','ppt-master'] = Field(default='standard',exclude_if=lambda value:value=='standard')
    templateWorkspace: bool = Field(default=False,exclude_if=lambda value:value is False)
    templateThemes: bool = Field(default=False,exclude_if=lambda value:value is False)
    stages: list[WorkflowStage] = Field(min_length=1, max_length=12)

    @property
    def ref(self):
        return f'{self.workflowId}@{self.revision}'


class SkillBundle(Model):
    schemaVersion: Literal[1] = 1
    workflow: WorkflowSpec
    skills: list[SkillSpec] = Field(min_length=1, max_length=24)

    @model_validator(mode='after')
    def references(self):
        refs = [s.ref for s in self.skills]
        stages = [s.stageId for s in self.workflow.stages]
        if len(refs) != len(set(refs)) or len(stages) != len(set(stages)):
            raise ValueError('工作流阶段或 skill 版本重复')
        for stage in self.workflow.stages:
            if not set(stage.skills) <= set(refs) or len(stage.skills) != len(set(stage.skills)):
                raise ValueError('工作流引用了缺失或重复的 skill 版本')
        return self


class SkillInvocation(Model):
    tool: Literal['invoke_skill']
    stageId: Id
    skillRef: VersionRef
    action: ToolCall


class SkillDecision(Model):
    reason: str = Field(min_length=1, max_length=300)
    action: Annotated[SkillInvocation | Finish | Ask, Field(discriminator='tool')]


class InspectionSkillInvocation(SkillInvocation):
    action: InspectionToolCall


class InspectionSkillDecision(Model):
    reason: str = Field(min_length=1, max_length=300)
    action: Annotated[InspectionSkillInvocation | Finish | Ask, Field(discriminator='tool')]


class ExportSkillInvocation(SkillInvocation):
    action: ExportToolCall


class ExportSkillDecision(Model):
    reason: str = Field(min_length=1, max_length=300)
    action: Annotated[ExportSkillInvocation | Finish | Ask, Field(discriminator='tool')]


class ImageSkillInvocation(SkillInvocation):
    action: ImageToolCall


class ImageSkillDecision(Model):
    reason: str = Field(min_length=1,max_length=300)
    action: Annotated[ImageSkillInvocation | Finish | Ask,Field(discriminator='tool')]


class ConversationSkillInvocation(SkillInvocation):
    action: ConversationToolCall


class ConversationSkillDecision(Model):
    reason: str = Field(min_length=1,max_length=300)
    action: Annotated[ConversationSkillInvocation | Finish | Ask,Field(discriminator='tool')]


class VisualSkillInvocation(SkillInvocation):
    action: VisualToolCall


class VisualSkillDecision(Model):
    reason: str = Field(min_length=1,max_length=300)
    action: Annotated[VisualSkillInvocation | Finish | Ask,Field(discriminator='tool')]


class SkillRuntime:
    def __init__(self, bundle):
        self.bundle = SkillBundle.model_validate(bundle)
        self.skills = {s.ref: s for s in self.bundle.skills}
        self.stages = {s.stageId: s for s in self.bundle.workflow.stages}

    def context(self, *, include_schemas=True, method_stages=()):
        tools = sorted({tool for skill in self.bundle.skills for tool in skill.tools})
        catalog=tool_catalog(tools)
        if not include_schemas:
            catalog={name:dict(description=value['description']) for name,value in catalog.items()}
        value=self.bundle.model_dump(mode='json')
        if self.bundle.workflow.revision>=9:
            refs={ref for stage in self.bundle.workflow.stages if stage.stageId in method_stages for ref in stage.skills}
            value['loadedMethods']=[s.model_dump(mode='json') for s in self.bundle.skills if s.ref in refs]
            value['skills']=[{k:v for k,v in skill.items() if k!='instructions'} for skill in value['skills']]
            value['methodLoading']='skills为方法索引，loadedMethods为当前任务相关阶段正文；制作或改稿工具进一步加载具体方法，逐页执行并记录版本。'
        return {**value, 'toolCatalog': catalog}

    def resolve(self, invocation, mode):
        value = invocation.model_dump(mode='json') if isinstance(invocation,SkillInvocation) else invocation
        invocation = VisualSkillInvocation.model_validate(value)
        stage = self.stages.get(invocation.stageId)
        if not stage or invocation.skillRef not in stage.skills:
            raise ValueError('该工作流阶段未开放此 skill')
        skill = self.skills[invocation.skillRef]
        if invocation.action.tool not in skill.tools:
            raise ValueError('此 skill 未开放该工具')
        if invocation.action.tool == 'create_deck' and mode != 'create':
            raise ValueError('skill 不能扩大本次任务的整稿替换授权')
        return invocation.action


# Explicit registration keeps API references separate from filesystem paths.
WORKFLOWS = {'presentation@1': APP / 'agent-skills/workflows/presentation.json',
             'presentation@2': APP / 'agent-skills/workflows/presentation-v2.json',
             'presentation@3': APP / 'agent-skills/workflows/presentation-v3.json',
             'presentation@4': APP / 'agent-skills/workflows/presentation-v4.json',
             'presentation@5': APP / 'agent-skills/workflows/presentation-v5.json',
             'presentation@6': APP / 'agent-skills/workflows/presentation-v6.json'}
WORKFLOWS['presentation@7']=APP/'agent-skills/workflows/presentation-v7.json'
WORKFLOWS['presentation@8']=APP/'agent-skills/workflows/presentation-v8.json'
WORKFLOWS['presentation@9']=APP/'agent-skills/workflows/presentation-v9.json'
WORKFLOWS['presentation@10']=APP/'agent-skills/workflows/presentation-v10.json'
WORKFLOWS['presentation@11']=APP/'agent-skills/workflows/presentation-v11.json'
WORKFLOWS['presentation@12']=APP/'agent-skills/workflows/presentation-v12.json'
WORKFLOWS['presentation@13']=APP/'agent-skills/workflows/presentation-v13.json'
WORKFLOWS['presentation@14']=APP/'agent-skills/workflows/presentation-v14.json'
WORKFLOWS['presentation@15']=APP/'agent-skills/workflows/presentation-v15.json'
WORKFLOWS['presentation@16']=APP/'agent-skills/workflows/presentation-v16.json'
WORKFLOWS['presentation@17']=APP/'agent-skills/workflows/presentation-v17.json'
WORKFLOWS['presentation@18']=APP/'agent-skills/workflows/presentation-v18.json'
WORKFLOWS['presentation@19']=APP/'agent-skills/workflows/presentation-v19.json'
WORKFLOWS['presentation@20']=APP/'agent-skills/workflows/presentation-v20.json'
WORKFLOWS['presentation@21']=APP/'agent-skills/workflows/presentation-v21.json'
WORKFLOWS['presentation@22']=APP/'agent-skills/workflows/presentation-v22.json'
WORKFLOWS['presentation@23']=APP/'agent-skills/workflows/presentation-v23.json'
WORKFLOWS['presentation@24']=APP/'agent-skills/workflows/presentation-v24.json'
WORKFLOWS['presentation@25']=APP/'agent-skills/workflows/presentation-v25.json'
WORKFLOWS['presentation@26']=APP/'agent-skills/workflows/presentation-v26.json'
WORKFLOWS['presentation@27']=APP/'agent-skills/workflows/presentation-v27.json'
WORKFLOWS['presentation@28']=APP/'agent-skills/workflows/presentation-v28.json'
WORKFLOWS['presentation@29']=APP/'agent-skills/workflows/presentation-v29.json'
WORKFLOWS['presentation@30']=APP/'agent-skills/workflows/presentation-v30.json'
WORKFLOWS['presentation@31']=APP/'agent-skills/workflows/presentation-v31.json'
WORKFLOWS['presentation@32']=APP/'agent-skills/workflows/presentation-v32.json'
WORKFLOWS['presentation@33']=APP/'agent-skills/workflows/presentation-v33.json'
WORKFLOWS['presentation@34']=APP/'agent-skills/workflows/presentation-v34.json'
WORKFLOWS['presentation@35']=APP/'agent-skills/workflows/presentation-v35.json'
WORKFLOWS['presentation@36']=APP/'agent-skills/workflows/presentation-v36.json'
WORKFLOWS['presentation@37']=APP/'agent-skills/workflows/presentation-v37.json'
WORKFLOWS['presentation@38']=APP/'agent-skills/workflows/presentation-v38.json'
WORKFLOWS['presentation@39']=APP/'agent-skills/workflows/presentation-v39.json'
WORKFLOWS['presentation@40']=APP/'agent-skills/workflows/presentation-v40.json'
WORKFLOWS['presentation@41']=APP/'agent-skills/workflows/presentation-v41.json'
WORKFLOWS['presentation@42']=APP/'agent-skills/workflows/presentation-v42.json'
WORKFLOWS['presentation@43']=APP/'agent-skills/workflows/presentation-v43.json'
WORKFLOWS['presentation@44']=APP/'agent-skills/workflows/presentation-v44.json'
WORKFLOWS['presentation@45']=APP/'agent-skills/workflows/presentation-v45.json'
WORKFLOWS['presentation@46']=APP/'agent-skills/workflows/presentation-v46.json'
WORKFLOWS['presentation@47']=APP/'agent-skills/workflows/presentation-v47.json'
WORKFLOWS['presentation@48']=APP/'agent-skills/workflows/presentation-v48.json'
WORKFLOWS['presentation@49']=APP/'agent-skills/workflows/presentation-v49.json'
WORKFLOWS['presentation@50']=APP/'agent-skills/workflows/presentation-v50.json'
WORKFLOWS['presentation@51']=APP/'agent-skills/workflows/presentation-v51.json'
WORKFLOWS['presentation@52']=APP/'agent-skills/workflows/presentation-v52.json'
WORKFLOWS['presentation@53']=APP/'agent-skills/workflows/presentation-v53.json'
WORKFLOWS['presentation@54']=APP/'agent-skills/workflows/presentation-v54.json'
WORKFLOWS['presentation@55']=APP/'agent-skills/workflows/presentation-v55.json'
WORKFLOWS['presentation@56']=APP/'agent-skills/workflows/presentation-v56.json'
WORKFLOWS['presentation@57']=APP/'agent-skills/workflows/presentation-v57.json'
WORKFLOWS['presentation@58']=APP/'agent-skills/workflows/presentation-v58.json'
WORKFLOWS['presentation@59']=APP/'agent-skills/workflows/presentation-v59.json'
WORKFLOWS['presentation@60']=APP/'agent-skills/workflows/presentation-v60.json'
WORKFLOWS['presentation@61']=APP/'agent-skills/workflows/presentation-v61.json'
WORKFLOWS['presentation@62']=APP/'agent-skills/workflows/presentation-v62.json'
WORKFLOWS['presentation@63']=APP/'agent-skills/workflows/presentation-v63.json'
WORKFLOWS['presentation@64']=APP/'agent-skills/workflows/presentation-v64.json'
WORKFLOWS['presentation@65']=APP/'agent-skills/workflows/presentation-v65.json'
WORKFLOWS['presentation@66']=APP/'agent-skills/workflows/presentation-v66.json'
WORKFLOWS['presentation@67']=APP/'agent-skills/workflows/presentation-v67.json'
WORKFLOWS['presentation@68']=APP/'agent-skills/workflows/presentation-v68.json'
WORKFLOWS['presentation@69']=APP/'agent-skills/workflows/presentation-v69.json'
WORKFLOWS['presentation@70']=APP/'agent-skills/workflows/presentation-v70.json'
WORKFLOWS['presentation@71']=APP/'agent-skills/workflows/presentation-v71.json'
WORKFLOWS['presentation@72']=APP/'agent-skills/workflows/presentation-v72.json'
SKILLS = {f'{name}@1': APP / 'agent-skills' / name for name in ('deck-compose', 'deck-revise', 'deck-deliver')}
SKILLS['deck-inspect@1'] = APP / 'agent-skills/deck-inspect'
SKILLS['deck-export@1'] = APP / 'agent-skills/deck-export'
SKILLS['deck-image@1'] = APP / 'agent-skills/deck-image'
SKILLS['deck-context@1'] = APP / 'agent-skills/deck-context'
SKILLS['deck-vision@1'] = APP / 'agent-skills/deck-vision'
for folder in (APP/'agent-skills').glob('ppt-*'):
    if (folder/'skill.json').is_file():
        value=read_json(folder/'skill.json')
        SKILLS[f"{value['skillId']}@{value['revision']}"]=folder


def register_skill_pack(manifest_path):
    """Mount a local method package; its files and tool bindings stay outside the host."""
    from pathlib import Path
    path=Path(manifest_path).resolve();value=read_json(path)
    for ref,definition in value.get('workflows',{}).items():
        workflow=WorkflowSpec.model_validate(definition)
        if workflow.ref!=ref:raise ValueError('工作流引用与声明的版本不同')
        WORKFLOWS[ref]=workflow
    for ref,definition in value.get('skills',{}).items():
        directory=(path.parent/definition['directory']).resolve()
        instructions='\n\n'.join((directory/name).read_text(encoding='utf-8-sig') for name in definition.get('instructions',['SKILL.md']))
        skill=SkillSpec.model_validate({**definition['metadata'],'instructions':instructions})
        if skill.ref!=ref:raise ValueError('Skill 引用与声明的版本不同')
        SKILLS[ref]=skill
    return value.get('defaultWorkflow')


def load_bundle(workflow_ref):
    if workflow_ref not in WORKFLOWS:
        raise ValueError('未注册的智能体工作流')
    source=WORKFLOWS[workflow_ref]
    workflow = source if isinstance(source,WorkflowSpec) else WorkflowSpec.model_validate(read_json(source))
    if workflow.ref != workflow_ref:
        raise ValueError('工作流文件的版本与注册信息不一致')
    skills = []
    for ref in sorted({ref for stage in workflow.stages for ref in stage.skills}):
        if ref not in SKILLS:
            raise ValueError('工作流引用的 skill 未注册')
        folder = SKILLS[ref]
        skill = folder if isinstance(folder,SkillSpec) else SkillSpec.model_validate({**read_json(folder / 'skill.json'),
                                         'instructions': (folder / 'SKILL.md').read_text(encoding='utf-8-sig')})
        if skill.ref != ref:
            raise ValueError('skill 文件的版本与注册信息不一致')
        skills.append(skill)
    return SkillBundle(workflow=workflow, skills=skills)


SKILL_DRIVER_SYSTEM = """
This task uses the workflow and skills supplied in context.workflowRuntime.
For any product tool, choose invoke_skill with an exact stageId, skillRef, and one nested action.
Use the selected skill's instructions as the method, within the user's goal and task mode.
Stages describe useful goals, not a mandatory checklist: skip, revisit or switch stages based on observations.
You do not need to invoke every skill. One invocation calls one registered tool; it does not run an entire script.
Tool permissions are the intersection of workflow stage, skill tool list, task mode, and product validation.
finish and ask_user remain host control actions. Only finish after the current deck was successfully built.
"""
