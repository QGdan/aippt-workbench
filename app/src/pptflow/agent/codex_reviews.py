"""Stage/round self-review receipts; observations are distinct from host checks."""
from typing import Literal
from pydantic import Field,field_validator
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

def record_review(ctx,value):
    spec=load_project(ctx.root).model_dump(mode='json');ids={p['slideId'] for p in spec['deck']['slides']}
    ids.update(p['slideId'] for p in (ctx.metadata.get('outlineSnapshot') or {}).get('outline',{}).get('pages',[]))
    if not set(value.reviewedSlides)<=ids or any(f.slideId and f.slideId not in ids for f in value.findings):raise ValueError('Review contains unknown slideId')
    published=read_json(ctx.folder/'published.json') if (ctx.folder/'published.json').is_file() else {}
    token=sha256(ctx.root/'project.json');build_current=bool(published and published.get('projectToken')==token);images={}
    if ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in (21,22,23,24,25):
        from .codex_tools import publication_current
        build_current=publication_current(ctx.root,ctx.folder,ctx.metadata).get('current') is True
    for file in (ctx.folder/'tools').glob('*/output.json'):
        item=read_json(file)
        if build_current and item.get('imageFile') and item.get('buildId')==published.get('buildId'):
            if sha256(contained(ctx.root,item['imageFile']))==item['sha256']:images[item['slideId']]=dict(file=item['imageFile'],sha256=item['sha256'])
    design=ctx.folder/'authoring/design.json'
    record=dict(**value.model_dump(mode='json'),status='needs_repair' if any(f.severity=='blocking' for f in value.findings) else 'passed',
        reviewer='production-agent',model=ctx.metadata['model']['model'],createdAt=now(),projectToken=token,
        buildId=published.get('buildId'),buildCurrent=build_current,pageImagesRead=images,designSha256=sha256(design) if design.is_file() else None,
        note='智能体审核声明；pageImagesRead只证明工具读取了对应页图，不等同于独立视觉验收。')
    if ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in (21,22,23,24,25):
        visual=bool(value.reviewedSlides) and set(value.reviewedSlides)<=set(images)
        record['visualStatus']='observed' if visual else 'not_checked'
        if record['status']=='passed' and not visual:record['status']='needs_attention'
        record['note']='生产者自查；实际页图未读取时视觉未查。即使读过页图，也不等于独立视觉验收。'
    previous=[read_json(f) for f in sorted((ctx.folder/'reviews').glob(value.stageId+'-*.json'))]
    keys=('summary','reviewedSlides','findings','projectToken','buildId','pageImagesRead','designSha256')
    reused=bool(previous and all(previous[-1].get(k)==record.get(k) for k in keys))
    if reused:record=previous[-1]
    else:
        record['round']=max(value.round or 1,max((r['round'] for r in previous),default=0)+1)
        write_json(ctx.folder/'reviews'/f"{value.stageId}-{record['round']:03d}.json",record)
    return dict(status='review_saved',stageId=value.stageId,round=record['round'],reused=reused,reviewStatus=record['status'],
        findings=len(value.findings),buildId=record['buildId'],actualImagesRead=sorted(images),**({'visualStatus':record.get('visualStatus')} if 'visualStatus' in record else {}))
