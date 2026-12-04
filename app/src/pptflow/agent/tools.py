"""Registered presentation tools shared by direct and skill-driven agents."""
from dataclasses import dataclass,replace
from pathlib import Path
from .production import studio_enabled
from typing import Annotated, Any, Callable, Literal

from pydantic import Field

from ..contracts import Model,Id,Box
from ..planning import plan_project
from ..revision import revise_project
from ..runtime import read_json, write_json
from ..workbench_ai import generate_plan_candidate, suggest_patch
from .office import render_office
from .images import generate_page_image


class CreateDeck(Model):
    tool: Literal['create_deck']
    instruction: str = Field(min_length=1, max_length=2500)


class ReviseSlide(Model):
    tool: Literal['revise_slide']
    slideId: str = Field(min_length=1, max_length=100)
    instruction: str = Field(min_length=1, max_length=2500)


class ReadSlide(Model):
    tool: Literal['read_slide']
    slideId: str = Field(min_length=1, max_length=100)


class BuildPreview(Model):
    tool: Literal['build_preview']


class InspectBuild(Model):
    tool: Literal['inspect_build']
    upstream: bool = False


class RenderOffice(Model):
    tool: Literal['render_office']


class GenerateImage(Model):
    tool: Literal['generate_image']
    slideId: Id
    elementId: Id
    prompt: str = Field(min_length=1,max_length=2500)
    boxPt: Box | None = None


class ReadConversation(Model):
    tool: Literal['read_conversation']
    roundNumber: int = Field(ge=1)
    answerOffset: int = Field(default=0,ge=0)


class ReadMaterials(Model):
    tool: Literal['read_materials'] = 'read_materials'
    sourceId: str | None = None


class ReviewSlide(Model):
    tool: Literal['review_slide']
    slideId: Id


class Finish(Model):
    tool: Literal['finish']
    summary: str = Field(min_length=1, max_length=1200)


class Ask(Model):
    tool: Literal['ask_user']
    question: str = Field(min_length=1, max_length=1200)


ToolName = Literal['create_deck', 'revise_slide', 'read_slide', 'build_preview', 'inspect_build', 'render_office', 'generate_image', 'read_conversation','review_slide','read_materials','generate_outline','revise_outline','save_outline']
ToolCall = Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview, Field(discriminator='tool')]
InspectionToolCall = Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild, Field(discriminator='tool')]
ExportToolCall = Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild | RenderOffice, Field(discriminator='tool')]
ImageToolCall = Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild | RenderOffice | GenerateImage, Field(discriminator='tool')]
ConversationToolCall = Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild | RenderOffice | GenerateImage | ReadConversation,Field(discriminator='tool')]
VisualToolCall = Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild | RenderOffice | GenerateImage | ReadConversation | ReviewSlide,Field(discriminator='tool')]


@dataclass
class ToolContext:
    bench: Any
    job: dict
    name: str
    folder: Path
    request: Any
    brief: dict
    spec: dict
    metadata: dict
    catalog: Path | None
    key_for: Callable[[Path], str | None]

    @property
    def root(self):
        return self.bench.root

    def step(self, suffix, title, fn, files=lambda result: [], mutates=False):
        return self.bench._step(self.job, self.name + ':' + suffix, title, fn, files, mutates)


def read_slide(ctx, action):
    page = next((p for p in ctx.spec['deck']['slides'] if p['slideId'] == action.slideId), None)
    if not page:
        raise ValueError('当前文稿没有此页，请使用实际 slideId')
    return dict(status='read', page=page)


def read_conversation(ctx,action):
    from .conversation import conversation_round
    if not ctx.metadata.get('followupContext'):raise ValueError('本次没有此前轮次的要求或问答')
    record=conversation_round(ctx.metadata['followupContext'],action.roundNumber,action.answerOffset)
    return dict(status='recalled',round=record,message='已读取第 '+str(action.roundNumber)+' 轮要求与问答')


def create_deck(ctx, action):
    if ctx.request.mode != 'create':
        raise ValueError('本次仅授权完善现有文稿，不能替换整稿')
    from .production import upstream_enabled
    if upstream_enabled(ctx.metadata):
        from .upstream_studio import studio
        return studio(ctx)
    if not ctx.catalog:
        raise ValueError('当前项目没有可用的布局目录')
    model_dir = ctx.root/'ai-runs'/ctx.job['id']/'page-compose' if ctx.metadata.get('outlineSnapshot') else ctx.folder/'compose'
    def candidate_plan():
        if ctx.metadata.get('outlineSnapshot'):
            from ..planning.pages import compose_outline
            return compose_outline(ctx,model_dir)
        return generate_plan_candidate(ctx.root,ctx.spec,ctx.brief,ctx.request.goal+'\n'+action.instruction,ctx.catalog,ctx.metadata['model'],ctx.key_for(model_dir),model_dir)
    candidate = ctx.step('candidate', '依据目标与材料制作初稿',
        candidate_plan,
        lambda r: [Path(r['plan']), Path(r['theme']), model_dir / 'output.json']+([Path(r['catalog'])] if r.get('catalog') else []))
    published = ctx.step('publish', '保存整稿',
        lambda: plan_project(ctx.root, candidate['plan'], candidate['theme'], candidate.get('catalog',ctx.catalog), allow_drafts=True), mutates=True)
    if studio_enabled(ctx.metadata) and published.get('published'):
        from .polish import polish_deck
        return polish_deck(ctx)
    return {**published, 'gaps': read_json(published['report']).get('gaps', [])}


def revise_slide(ctx, action):
    if ctx.request.reviewSlides and action.slideId not in ctx.request.reviewSlides:raise ValueError('本次只修改用户指定的页面')
    from .production import upstream_enabled
    if upstream_enabled(ctx.metadata):
        from .upstream_studio import source_snapshot,studio
        source=source_snapshot(ctx)
        if source and source.get('templatePack') and not source.get('nativeTemplate'):
            request=ctx.request.model_copy(update=dict(mode='improve',reviewSlides=[action.slideId],goal=ctx.request.goal+'\n本次指定页修改：'+action.instruction))
            return studio(replace(ctx,request=request),source,revisions={action.slideId:action.instruction})
    canvas = ctx.spec['deck']['canvas']
    edit = dict(slideId=action.slideId, region=dict(x=0, y=0, w=canvas['widthPt'], h=canvas['heightPt']), instruction=action.instruction)
    model_dir = ctx.folder / 'revise'
    ctx.step('candidate', '修改指定页面', lambda: suggest_patch(ctx.root, ctx.spec, edit,
        ctx.bench.store.get(ctx.root, ctx.job['id'])['expectedToken'], ctx.metadata['layouts'], ctx.metadata['model'], ctx.key_for(model_dir), model_dir,
        **({'methods':dict(skills=[s for s in ctx.metadata['skillBundle']['skills'] if s['skillId'] in ('ppt-local-refine','ppt-office-handoff','ppt-deck-editor','ppt-deliver')])} if ctx.metadata.get('skillBundle') and ctx.metadata['skillBundle']['workflow']['revision']>=9 else {})),
        lambda r: [model_dir / 'patch.json', model_dir / 'selection.json', model_dir / 'output.json'])
    return ctx.step('publish', '保存页面修改', lambda: revise_project(ctx.root, model_dir / 'patch.json', ctx.catalog), mutates=True)


def build_preview(ctx, action):
    from .production import upstream_enabled
    if upstream_enabled(ctx.metadata) and not ctx.metadata.get('_polishing'):
        from .upstream_studio import studio,source_snapshot
        source=source_snapshot(ctx)
        if source:return studio(ctx,source)
    if studio_enabled(ctx.metadata) and not ctx.metadata.get('_polishing'):
        from .polish import polish_deck
        return polish_deck(ctx)
    built = ctx.step('build', '生成可编辑 PPTX', lambda: ctx.bench.build_task(ctx.job, ctx.name + ':build', ctx.metadata['config']),
                     lambda r: [Path(r['file'])], True)
    ctx.step('preview', '生成网页预览', lambda: ctx.bench.preview_task(built['buildId'], ctx.metadata['config']),
             lambda r: [ctx.root / 'builds' / built['buildId'] / 'preview/index.html'], True)
    return dict(status='generated', buildId=built['buildId'], projectToken=built['projectToken'])


def inspect_build(ctx, action):
    from ..checks import check_presentation
    report_file = ctx.folder/'inspection/report.json'
    def check():
        report = check_presentation(ctx.root,ctx.metadata['layouts'],upstream=action.upstream)
        write_json(report_file,report)
        return dict(status='inspected',quality=report,message='结构检查通过' if report['status']=='passed' else '结构检查发现需要处理的问题')
    return ctx.step('inspection','检查文稿与 PPTX 结构',check,lambda r:[report_file])


@dataclass(frozen=True)
class RegisteredTool:
    parameters: type[Model]
    description: str
    handler: Callable


TOOLS = {
    'read_conversation': RegisteredTool(ReadConversation,'按轮次读取本任务冻结的此前要求、结果摘要与分页问答；不读取其他项目。',read_conversation),
    'read_slide': RegisteredTool(ReadSlide, '读取指定页的完整对象。', read_slide),
    'create_deck': RegisteredTool(CreateDeck, '按当前目标和资料重新制作整稿；需 create 授权。', create_deck),
    'revise_slide': RegisteredTool(ReviseSlide, '使用现有对象和主题修改指定页。', revise_slide),
    'build_preview': RegisteredTool(BuildPreview, '编译当前修订，生成可编辑 PPTX 与网页预览。', build_preview),
    'inspect_build': RegisteredTool(InspectBuild, '零模型调用检查结构、原生对象、图表与工作簿数据，并复用已有Office导出/边界证据；upstream可调用固定PPT-master交付检查。不启动Office，不代替看图。', inspect_build),
    'render_office': RegisteredTool(RenderOffice, '按需用 PowerPoint 导出当前稿 PDF 和逐页 PNG，核对实际文件与文字边界；保留用户 Office 会话。', render_office),
    'generate_image': RegisteredTool(GenerateImage, '用独立生图模型生成一张插图；替换指定图片，或用 boxPt 在指定页新增独立图片。', generate_page_image),
}
from .vision import review_slide
TOOLS['review_slide']=RegisteredTool(ReviewSlide,'对当前稿指定页的真实 Office 页图生成有来源的视觉意见；需图像输入能力实测通过，不是人工审核。',review_slide)


def read_materials(ctx,action):
    from ..planning.draft import material_context
    value=material_context(ctx.spec)
    if action.sourceId:value['documents']=[d for d in value['documents'] if d['sourceId']==action.sourceId]
    return value

def outline_handler(kind):
    def run(ctx,request):
        from ..planning import draft
        return getattr(draft,kind)(ctx,request)
    return run

from ..planning.draft_models import OutlineGenerateRequest,OutlineChatRequest,OutlineSaveRequest
TOOLS.update({
    'read_materials':RegisteredTool(ReadMaterials,'读取已上传资料的解析内容和来源定位。',read_materials),
    'generate_outline':RegisteredTool(OutlineGenerateRequest,'使用资料理解与叙事Skill生成逐页大纲，不发布PPT。',outline_handler('create_outline')),
    'revise_outline':RegisteredTool(OutlineChatRequest,'根据聊天要求修改当前大纲，保留对话和版本。',outline_handler('revise_outline')),
    'save_outline':RegisteredTool(OutlineSaveRequest,'保存用户直接编辑的大纲。',outline_handler('save_outline')),
})


def tool_catalog(names):
    return {name: dict(description=TOOLS[name].description, inputSchema=TOOLS[name].parameters.model_json_schema()) for name in names}


def execute(ctx, action):
    tool = TOOLS.get(action.tool)
    if tool is None:
        raise ValueError('未注册的制作工具：' + action.tool)
    action = tool.parameters.model_validate(action.model_dump(mode='json'))
    from time import monotonic
    from .store import now
    write_json(ctx.folder/'tool-call.json',dict(tool=action.tool,arguments=action.model_dump(mode='json')))
    started=now();clock=monotonic()
    ctx.bench.store.update(ctx.root,ctx.job['id'],'tool.started',progress=dict(operationId=ctx.name,tool=action.tool,startedAt=started))
    failed=False
    try:return tool.handler(ctx, action)
    except Exception:
        failed=True;raise
    finally:
        ctx.bench.store.update(ctx.root,ctx.job['id'],'tool.returned',progress=dict(operationId=ctx.name,tool=action.tool,
            startedAt=started,finishedAt=now(),seconds=round(monotonic()-clock,3),raised=failed))
