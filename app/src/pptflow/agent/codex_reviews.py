"""Stage/round self-review receipts; observations are distinct from host checks."""
from typing import Literal
from pydantic import Field,field_validator
from .routes import PRESENTATION_REVISION
from ..contracts import Model,Id,contained,load_project
from ..runtime import read_json,write_json,sha256
from .store import now

class ReviewFinding(Model):
    slideId:Id|None=None
    category:Literal['fact','visual','delivery']
    severity:Literal['blocking','advisory']
    problem:str=Field(min_length=1,max_length=600)
    fix:str=Field(min_length=1,max_length=600)

    @field_validator('severity',mode='before')
    @classmethod
    def host_severity(cls,value):
        # Inspectors already use these names; copying a warning is not a new review.
        return {'error':'blocking','warning':'advisory','suggestion':'advisory'}.get(value,value) if isinstance(value,str) else value

    @field_validator('category',mode='before')
    @classmethod
    def host_category(cls,value):
        return {'page':'visual','existing_out_of_scope':'delivery'}.get(value,value) if isinstance(value,str) else value

class StageReview(Model):
    stageId:Literal['planning','design','production','refinement','delivery']
    round:int|None=Field(default=None,ge=1)
    summary:str=Field(min_length=1,max_length=1500)
    reviewedSlides:list[Id]=Field(default_factory=list,max_length=100)
    findings:list[ReviewFinding]=Field(default_factory=list,max_length=50)

class VisualReading(Model):
    slideId:Id
    firstImpression:str=Field(min_length=1,max_length=300)
    readerAnswer:str=Field(min_length=1,max_length=600)
    hierarchy:str=Field(min_length=1,max_length=600)
    verdict:Literal['clear','needs_revision','uncertain']

    @field_validator('firstImpression','readerAnswer','hierarchy')
    @classmethod
    def actual_observation(cls,value):
        if not value.strip():raise ValueError('请说明实际看见的内容')
        return value.strip()


class VisualReview(StageReview):
    visualReadings:list[VisualReading]=Field(default_factory=list,max_length=100)


class DesignReading(VisualReading):
    craft: Literal['distinctive','ordinary','needs_revision','uncertain'] = Field(default='uncertain',
        description='Visual design quality, separate from reading clarity. Ordinary means legible but generic.')
    craftEvidence: str = Field(default='',max_length=600,
        description='Name visible composition, type, material or rhythm choices and what would be lost by replacing them with a generic layout.')


class DesignReview(VisualReview):
    visualReadings: list[DesignReading] = Field(default_factory=list,max_length=100)


def assess_craft(record, direction):
    """Separate authored judgments from measurements. No inference from a clear answer."""
    statuses=[]
    for row in record['visualReadings']:
        judgment=row.get('craft','uncertain') if row.get('craftEvidence','').strip() else 'uncertain'
        row['craft']=judgment
        statuses.append(judgment)
    if set(direction['pages'])!={r['slideId'] for r in record['visualReadings']}:
        statuses.append('uncertain')
    record['craftStatus']=next((s for s in ('needs_revision','ordinary','uncertain') if s in statuses),
                               'distinctive' if statuses else 'uncertain')
    if record['craftStatus']!='distinctive' and record['status']=='passed':
        record['status']='needs_attention'


def page_measurements(office,number):
    from ..audit import text_overflows
    rows=[r for r in office['textBounds'] if r['slide']==number]
    return dict(groupTextMeasured=bool(office.get('groupTextMeasured')),measured=len(rows),
                grouped=sum(bool(r.get('groupPath')) for r in rows),
                overflow=[dict(name=r['name'],shapeId=r.get('shapeId'),groupPath=r.get('groupPath',[]),
                               sizePt=r.get('fontSize'),frame=r['frame'],bound=r['bound'],
                               font=r.get('eastAsianFont') or r.get('fontName'),lines=r.get('lineCount'))
                          for r in rows if text_overflows(r)])


def assess_readings(record):
    readings=record['visualReadings']
    observed={item['slideId'] for item in readings}
    target=set(record['reviewedSlides'])
    if len(observed)!=len(readings) or not observed<=target.intersection(record['pageImagesRead']):
        raise ValueError('每页视觉判断必须唯一，并绑定本次已读取的发布页图')
    for item in readings:
        if item['verdict']=='needs_revision' and not any(
            f['slideId']==item['slideId'] and f['category']=='visual' and f['severity']=='blocking'
            for f in record['findings']):
            raise ValueError('请在 findings 中指出该页具体视觉问题、位置及修改建议，标为 blocking')
    complete=bool(target) and target==observed
    uncertain=any(r['verdict']=='uncertain' for r in readings)
    overflow=any(record['pageImagesRead'][sid]['officeText']['overflow'] for sid in observed)
    record['visualStatus']=('needs_revision' if any(r['verdict']=='needs_revision' for r in readings)
                            else 'uncertain' if uncertain else 'reviewed' if complete else 'incomplete')
    if record['status']=='passed' and (not complete or uncertain or overflow):
        record['status']='needs_attention'


def record_review(ctx,value):
    spec=load_project(ctx.root).model_dump(mode='json');ids={p['slideId'] for p in spec['deck']['slides']}
    ids.update(p['slideId'] for p in (ctx.metadata.get('outlineSnapshot') or {}).get('outline',{}).get('pages',[]))
    if not set(value.reviewedSlides)<=ids or any(f.slideId and f.slideId not in ids for f in value.findings):raise ValueError('Review contains unknown slideId')
    published=read_json(ctx.folder/'published.json') if (ctx.folder/'published.json').is_file() else {}
    token=sha256(ctx.root/'project.json');build_current=bool(published and published.get('projectToken')==token);images={}
    if ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in range(21,PRESENTATION_REVISION+1):
        from .codex_tools import publication_current
        build_current=publication_current(ctx.root,ctx.folder,ctx.metadata).get('current') is True
    measured=ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in range(28,PRESENTATION_REVISION+1)
    if measured and build_current:
        from ..compiler import find_build
        build=find_build(ctx.root,published['buildId'])
        report=contained(build,published['officeReport'])
        office=read_json(report)
        numbers={s['slideId']:i for i,s in enumerate(read_json(build/'project.json')['deck']['slides'],1)}
    for file in (ctx.folder/'tools').glob('*/output.json'):
        item=read_json(file)
        if build_current and item.get('imageFile') and item.get('buildId')==published.get('buildId'):
            path=contained(ctx.root,item['imageFile'])
            if measured:
                number=numbers.get(item.get('slideId'))
                if (not number or item.get('officeReport')!=published['officeReport']
                        or path!=report.parent/f'slide-{number:03d}.png'):continue
            if sha256(path)==item['sha256']:
                evidence=dict(file=item['imageFile'],sha256=item['sha256'])
                if measured:evidence.update(officeText=page_measurements(office,number),officeReport=published['officeReport'])
                if ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in range(73,PRESENTATION_REVISION+1) and item.get('readerTask'):
                    evidence['readerTask']=item['readerTask']
                if ctx.metadata.get('artDirection') and item.get('compositionSignals'):
                    evidence['compositionSignals']=item['compositionSignals']
                images[item['slideId']]=evidence
    design=ctx.folder/'authoring/design.json'
    record=dict(**value.model_dump(mode='json'),status='needs_repair' if any(f.severity=='blocking' for f in value.findings) else 'passed',
        reviewer='production-agent',model=ctx.metadata['model']['model'],createdAt=now(),projectToken=token,
        buildId=published.get('buildId'),buildCurrent=build_current,pageImagesRead=images,designSha256=sha256(design) if design.is_file() else None,
        note='智能体审核声明；pageImagesRead只证明工具读取了对应页图，不等同于独立视觉验收。')
    if ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in range(21,PRESENTATION_REVISION+1):
        visual=bool(value.reviewedSlides) and set(value.reviewedSlides)<=set(images)
        record['visualStatus']='observed' if visual else 'not_checked'
        if record['status']=='passed' and not visual:record['status']='needs_attention'
        record['note']='生产者自查；实际页图未读取时视觉未查。即使读过页图，也不等于独立视觉验收。'
    if measured:
        record['officeReport']=published.get('officeReport') if build_current else None
        record.setdefault('visualReadings',[])
        assess_readings(record)
        if ctx.metadata.get('artDirection') and value.stageId=='delivery':
            assess_craft(record,ctx.metadata['artDirection'])
        if ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in range(73,PRESENTATION_REVISION+1):
            # Record the author's original claim separately, after the rendering was read.
            for page in published.get('pageInputs',{}).get('pages',[]):
                evidence=images.get(page['slideId'],{})
                if not evidence.get('readerTask'):continue
                plan=(page.get('blueprint') or {}).get('blueprint') or {}
                evidence['designEvidence']={k:plan[k] for k in ('takeaway','evidenceGrouping','visualChoice') if plan.get(k)}
    if ctx.metadata.get('orchestration'):
        record.update(reviewer='supervisor',note='主管质检，依据当前发布页图与文件回执。未执行独立盲评，不代表用户签收。')
    previous=[read_json(f) for f in sorted((ctx.folder/'reviews').glob(value.stageId+'-*.json'))]
    keys=('summary','reviewedSlides','findings','projectToken','buildId','pageImagesRead','designSha256')
    if measured:keys+=('visualReadings','officeReport','visualStatus','status')
    if 'craftStatus' in record:keys+=('craftStatus',)
    reused=bool(previous and all(previous[-1].get(k)==record.get(k) for k in keys))
    if reused:record=previous[-1]
    else:
        record['round']=max(value.round or 1,max((r['round'] for r in previous),default=0)+1)
        write_json(ctx.folder/'reviews'/f"{value.stageId}-{record['round']:03d}.json",record)
    return dict(status='review_saved',stageId=value.stageId,round=record['round'],reused=reused,reviewStatus=record['status'],
        **({'craftStatus':record['craftStatus']} if 'craftStatus' in record else {}),
        findings=len(value.findings),buildId=record['buildId'],actualImagesRead=sorted(images),**({'visualStatus':record.get('visualStatus')} if 'visualStatus' in record else {}))
