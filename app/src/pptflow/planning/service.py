"""Validate a human/model-authored plan and hand actual evidence to the existing composer."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import uuid
from ..contracts import contained,load_project
from ..layouts import compose,publish_composition
from ..runtime import APP,read_json,write_json,sha256
from ..agent.mutation import project_write, encoded
from hashlib import sha256 as hash_bytes
from .models import PlanningInput,Outline,AssetPlan
from .evidence import resolve_ledger


def source_label(loc):
    parts=[loc['sourceId']]
    if loc.get('pageIndex') is not None:parts.append('物理页'+str(loc['pageIndex']+1))
    if loc.get('printedPage'):parts.append('印刷页'+loc['printedPage'])
    if loc.get('cell'):parts.append((loc.get('sheet') or 'CSV')+'!'+loc['cell'])
    if loc.get('paragraph'):parts.append('段落 '+loc['paragraph'])
    return ' / '.join(parts)


def claim_text(value,claims,allowed):
    id=value['claimRef']
    if id not in allowed:raise ValueError('Slot claim must belong to its slide/task: '+id)
    if set(value)-{'type','claimRef','field','suffix','decimals'}:raise ValueError('Unsupported claim slot field')
    claim=claims[id];field=value.get('field','text')
    if field=='value':
        decimals=value.get('decimals',claim['precision'])
        if type(decimals)!=int or not 0<=decimals<=10:raise ValueError('Claim decimals must be 0–10')
        if claim['value'] is None:raise ValueError('Claim lacks numeric value: '+id)
        return f'{claim["value"]:.{decimals}f}'+value.get('suffix','')
    if field=='text':return claim['text']
    raise ValueError('Claim field must be text or value')


def prepare_plan(spec,input,theme,catalog,*,allow_drafts=False):
    plan=PlanningInput.model_validate(input)
    ledger=resolve_ledger(spec,plan.ledger);claims={c['claimId']:c for c in ledger['claims']}
    pages={p.slideId:p for p in plan.slides}
    if len(pages)!=len(plan.slides):raise ValueError('Duplicate slide ID')
    tasks={t.taskId:t for t in plan.assetTasks}
    if len(tasks)!=len(plan.assetTasks):raise ValueError('Duplicate asset task ID')
    assets={a['assetId']:a for a in spec['assetManifest']['assets']};datasets={d['datasetId']:d for d in spec['datasets']}
    resolved_slots={p.slideId:deepcopy(p.slots) for p in plan.slides}
    records=[];gaps=[]
    for task in plan.assetTasks:
        if task.slideId not in pages:raise ValueError('Asset task references unknown slide: '+task.taskId)
        page=pages[task.slideId]
        if any(i not in page.claimIds for i in task.claimIds):raise ValueError('Task claims must belong to its slide: '+task.taskId)
        if any(i not in claims for i in task.claimIds):raise ValueError('Unknown task claim: '+task.taskId)
        evidence=[loc for id in task.claimIds for loc in claims[id]['evidence']]
        value=None;reason=''
        if task.kind=='chart':
            data=datasets.get(task.dataRef)
            if data:
                value=dict(type='chart',chartType=task.chartType,dataRef=task.dataRef);evidence+=data['sourceRefs']
                if not data['synthetic'] and not task.claimIds:raise ValueError('Real chart task requires supporting claims: '+task.taskId)
                if data['synthetic'] and not any(claims[i]['kind']=='synthetic' for i in task.claimIds):
                    raise ValueError('Synthetic chart requires an explicitly labeled synthetic claim')
                if not data['synthetic'] and not any(claims[i]['datasetBinding'] and claims[i]['datasetBinding']['datasetId']==task.dataRef for i in task.claimIds):
                    raise ValueError('Chart claims must include a binding to its dataRef: '+task.taskId)
            else:reason='尚无对应结构化数据集'
        elif task.kind in ('image','svg'):
            asset=assets.get(task.assetRef)
            if asset and asset['kind']==task.kind:
                if asset.get('locator'):evidence.append(asset['locator'])
                value=dict(type=task.kind,assetRef=task.assetRef)
                if task.kind=='image':value['fit']='contain'
                elif task.conversionRef:value['conversionRef']=task.conversionRef.model_dump(mode='json')
                else:value=None;reason='SVG尚无固定转换结果'
            else:reason='素材未登记或类型不符'
        elif task.kind=='table':
            if task.rows and task.claimIds:
                rows=task.model_dump(mode='json')['rows']
                rows=[[claim_text(cell,claims,task.claimIds) if isinstance(cell,dict) else cell for cell in row] for row in rows]
                value=dict(type='table',rows=rows)
            else:reason='需要明确表格单元格及依据主张'
        else:
            reason='关系图任务已保留；需提供可用SVG模块或后续关系布局实现'
        if task.slot:
            if task.slot in resolved_slots[task.slideId]:raise ValueError('Visual task overlaps an existing slot: '+task.taskId)
            # A layout slot is mandatory even when its task was marked optional.
            if value:resolved_slots[task.slideId][task.slot]=value
            elif not task.required:gaps.append(dict(taskId=task.taskId,reason='模板槽位缺少内容：'+reason))
        if not value and task.required:gaps.append(dict(taskId=task.taskId,reason=reason))
        records.append(dict(**task.model_dump(mode='json'),status='available' if value else 'missing',reason=reason,evidence=evidence))
    brief=plan.brief.model_dump(mode='json') if plan.brief else spec['brief']
    main=sum(p.durationSeconds for p in plan.slides if p.section=='main')
    appendix=sum(p.durationSeconds for p in plan.slides if p.section=='appendix')
    budget=brief['durationMinutes']*60
    if main>budget+1e-6:gaps.append(dict(reason=f'主文讲述时间 {main:g}s 超出预算 {budget:g}s；请改写或移入附录'))
    content=[];outline=[]
    for page in plan.slides:
        if len(set(page.claimIds))!=len(page.claimIds):raise ValueError('Duplicate page claim ID: '+page.slideId)
        if any(i not in claims for i in page.claimIds):raise ValueError('Unknown page claim: '+page.slideId)
        labels=[];limitations=[];evidence=[]
        for id in page.claimIds:
            claim=claims[id];evidence+=claim['evidence']
            if claim['qualifier']:limitations.append(claim['qualifier'])
            if claim['kind'] in ('fact','calculation') and claim['status']!='verified':
                if allow_drafts and claim['status']=='unverified' and claim['evidence'] and claim['qualifier']:
                    labels.append('草稿 · 资料待核对')
                elif page.section=='appendix' and claim['qualifier']:labels.append('待核对：'+claim['qualifier'])
                else:gaps.append(dict(slideId=page.slideId,claimId=id,reason='事实/计算尚未核实或存在未解决冲突'))
            elif claim['kind'] in ('inference','assumption','synthetic'):
                if not claim['qualifier']:raise ValueError('Inference/assumption/synthetic requires a visible qualifier: '+id)
                labels.append({'inference':'推断','assumption':'假设','synthetic':'示例'}[claim['kind']]+'：'+claim['qualifier'])
        slots=resolved_slots[page.slideId];body=[]
        for name,value in slots.items():
            if 'claimRef' in value:
                id=value['claimRef']
                if value.get('type')!='text':raise ValueError('Claim binding requires a text slot')
                text=claim_text(value,claims,page.claimIds)
                slots[name]=dict(type='text',text=text);value=slots[name]
                body.append(dict(slot=name,text=text,claimId=id))
            elif value.get('text'):body.append(dict(slot=name,text=value['text']))
        unique=[]
        for loc in evidence:
            if loc not in unique:unique.append(loc)
        notes=page.speakerNotes+'\n\n主张与证据：\n'+'\n'.join(
            f'[{claims[id]["kind"]}/{claims[id]["status"]}] {claims[id]["text"]}'+
            ('\n限定：'+claims[id]['qualifier'] if claims[id]['qualifier'] else '')+
            ('\n计算：'+claims[id]['formula'] if claims[id]['formula'] else '')+
            '\n'+'\n'.join(source_label(loc) for loc in claims[id]['evidence']) for id in page.claimIds)
        if catalog.get('footnotePolicy')=='compact':
            from .footnotes import compact_footer
            footer=compact_footer(page.footer,labels)
        else:footer=page.footer+(' | '+'；'.join(dict.fromkeys(labels)) if labels else '')
        content.append(dict(slideId=page.slideId,layoutId=page.layoutId,headline=page.headline,label=page.label,
            footer=footer,notes=notes,claimIds=page.claimIds,slots=slots))
        role=catalog['layouts'].get(page.layoutId,{}).get('role',page.layoutId)
        outline.append(dict(slideId=page.slideId,role=role,headline=page.headline,objective=page.objective,
            section=page.section,durationSeconds=page.durationSeconds,claimIds=page.claimIds,evidence=unique,
            bodyBlocks=body,speakerNotes=notes,visualTaskIds=[t.taskId for t in plan.assetTasks if t.slideId==page.slideId],limitations=limitations))
    outline=Outline(narrative=plan.narrative,mainSeconds=main,appendixSeconds=appendix,budgetSeconds=budget,slides=outline,
        sourceReviewNotes=['事实核验记录来自输入reviewNote；结构校验不等于自动验证自然语言是否真实。',
        '计算仅支持明确主张数值的四则运算；不会自动推断因果、单位换算或补图内年度序列。',
        *[c['claimId']+'：'+c['reviewNote'] for c in claims.values() if c['reviewNote']]]).model_dump(mode='json')
    assets_plan=AssetPlan(tasks=records).model_dump(mode='json')
    content=dict(schemaVersion=1,catalogRef=plan.catalogRef,slides=content)
    result=None
    if not gaps:
        candidate=deepcopy(spec);candidate.update(brief=brief,ledger=ledger)
        result=compose(candidate,content,theme,catalog)
    return dict(ledger=ledger,outline=outline,assetPlan=assets_plan,content=content,gaps=gaps,project=result)


@project_write
def plan_project(project,input_path,theme_path=None,catalog_path=None,*,allow_drafts=False):
    root=Path(project).resolve();spec=load_project(root).model_dump(mode='json')
    before=(root/'project.json').read_bytes()
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8]
    dest=root/'plans'/run_id;dest.mkdir(parents=True)
    report=dict(schemaVersion=1,runId=run_id,status='running',published=False)
    publishing=False
    try:
        raw=read_json(input_path);write_json(dest/'plan-input.json',raw)
        theme=read_json(theme_path or APP/'themes/research-editorial.json')
        catalog=read_json(catalog_path or APP/'layouts/research-editorial.json')
        prepared=prepare_plan(spec,raw,theme,catalog,allow_drafts=allow_drafts)
        outputs={'claims.json':prepared['ledger'],'outline.json':prepared['outline'],
                 'asset-plan.json':prepared['assetPlan'],'layout-content.json':prepared['content']}
        for name,value in outputs.items():write_json(dest/name,value)
        report.update(gaps=prepared['gaps'],mainSeconds=prepared['outline']['mainSeconds'],appendixSeconds=prepared['outline']['appendixSeconds'])
        if prepared['gaps']:
            report['status']='needs_materials';write_json(dest/'report.json',report)
            return dict(status='needs_materials',published=False,gaps=prepared['gaps'],report=str(dest/'report.json'))
        for page in prepared['content']['slides']:
            for value in page['slots'].values():
                if value.get('conversionRef'):
                    ref=value['conversionRef'];file=contained(root,ref['path'])
                    if sha256(file)!=ref['sha256']:raise ValueError('SVG conversion hash mismatch')
        if before!=(root/'project.json').read_bytes():raise ValueError('Project changed during planning; retry')
        extra={**outputs,'plan-input.json':raw}
        extra.pop('layout-content.json')
        revision=prepared['project']['deck']['revision']
        receipt=str(root/'revisions'/f'{revision:04d}'/'composition.json')
        report.update(status='planned',published=True,revision=revision,receipt=receipt,
            projectSha256=hash_bytes(encoded(prepared['project'])).hexdigest(),files={p.name:sha256(p) for p in dest.iterdir() if p.is_file()})
        public=dict(status='planned',published=True,revision=revision,slides=len(prepared['project']['deck']['slides']),
            mainSeconds=prepared['outline']['mainSeconds'],appendixSeconds=prepared['outline']['appendixSeconds'],report=str(dest/'report.json'),receipt=receipt)
        publishing=True
        return publish_composition(root,spec,prepared['project'],prepared['content'],theme,catalog,extra,
            project_files={'claims.json':prepared['ledger'],'layout-content.json':prepared['content'],
                           str((dest/'report.json').relative_to(root)):report},public_result=public)
    except Exception as exc:
        report.update(status='failed',error=str(exc));write_json(dest/('failure.json' if publishing else 'report.json'),report);raise
