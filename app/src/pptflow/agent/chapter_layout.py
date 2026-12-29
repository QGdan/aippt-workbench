"""Opt-in editorial studies within one free-layout chapter. Preview is not authoring or publication."""
from copy import copy
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from pydantic import Field,model_validator

from ..contracts import Model,Id
from ..runtime import APP,read_json,write_json,sha256
from .codex_tools import stable_hash
from .page_gallery import Alternative,alternate
from .representative_page import render_isolated,copy_page
from .usage import current_run


class Study(Model):
    slideId: Id
    assetId: Id|None=None
    focus: str|None=Field(default=None,pattern=r'^b[1-9][0-9]*$')
    proofId: str|None=Field(default=None,pattern='^[a-f0-9]{16}$')
    reason: str|None=Field(default=None,min_length=1,max_length=380)

    @model_validator(mode='after')
    def one_operation(self):
        if self.proofId:
            if self.focus or self.assetId or not (self.reason or '').strip():
                raise ValueError('选稿仅传 slideId、proofId 和读图取舍 reason')
        elif self.reason or bool(self.focus)==bool(self.assetId):
            raise ValueError('试排只指定一项：来源照片 assetId 或有依据的主张 focus=bN')
        return self


def eligible(meta,pages):
    if (meta.get('orchestration',{}).get('revision',0)<4 or meta.get('templatePackages') or
            meta['executionRoute']['id']!='svg-native' or len(meta['outlineSnapshot']['outline']['pages'])<2):
        return []
    result=[]
    for page in pages:
        sid=page['slideId'];sel=meta.get('layoutSelections',{}).get(sid) or {}
        kind=meta['artDirection']['pages'][sid]['kind']
        if (kind in ('scene','editorial','decision','close','exercise') and page.get('bullets') and
                not any(sel.get(k) for k in ('sourceSlide','hybridBackground','dataRole','nativeTableDemand'))):
            result.append(sid)
    return result


def study(tools,value):
    meta=tools.ctx.metadata;scope=meta['chapterScope'];sid=value.slideId
    if sid not in scope.get('studyPages',[]):raise ValueError('本页不在自由构图试排范围')
    index=next(i for i,p in enumerate(tools.pages,1) if p['slideId']==sid)
    page=tools.pages[index-1];entry,revision=tools.blueprint(sid);bp=entry['blueprint']
    if bp['pageMode']!='svg-native' or bp.get('backgroundRef') or (tools.folder/'pages'/sid/'authored.json').exists():
        raise ValueError('仅对已设计、未写入的独立自由页试排')
    design=read_json(tools.folder/'design.json');contract=meta['designContract']
    base=stable_hash([page,entry,contract,{k:v for k,v in design.items() if k!='pages'}])
    root=tools.folder/'studies'/sid;root.mkdir(parents=True,exist_ok=True)
    from ..production_scope import scratch
    temp=scratch(APP.parent/'tmp')
    with TemporaryDirectory(dir=temp,prefix='study-') as work:
        unit=copy(tools);unit.pages=[page];unit.folder=Path(work)
        write_json(unit.folder/'design.json',dict(design,pages=[entry]))
        if value.proofId:
            return adopt(tools,unit,value,base,root,index,design)
        from .editorial_studies import studies
        photo=None;source=(bp.get('assetPlan') or {}).get('mainSource')
        if value.assetId:
            if source!='registered' or value.assetId not in scope['assets']:
                raise ValueError('试排图片必须是蓝图要求的本章已登记原图')
            photo=tools.source_asset(tools.effective_spec(),value.assetId)
            if photo['sourceId'] not in page.get('sourceIds',[]):raise ValueError('原图与本页来源不匹配')
            photo.update(assetId=value.assetId,path=tools.ctx.root/photo['imageFile'])
        elif source!='editable':
            raise ValueError('主张试排仅限纯文字蓝图，不移除已经规划的图像')
        views=[];failures=[]
        guidance=('以主体可辨认的细节选图幅，不能只因题名更醒目就缩小证据。' if photo else
                  '检查标题和主张是否重复表达同一件事。若两图都重复，按原蓝图手写，不重复放大同义句。')
        for name,alt in studies(page,bp,contract,tools.knowledge,photo=photo,focus=value.focus):
            if run:=current_run.get():run.check()
            with TemporaryDirectory(dir=temp,prefix='try-') as tmp:
                try:
                    branch,feedback=alternate(unit,alt,tmp)
                    png=Path(tmp)/'proof.png'
                    proof=render_isolated(branch,branch.folder,sid,1,png)
                except ValueError as exc:
                    failures.append(dict(layout=name,error=str(exc)[:280]));continue
                if any(v['sha256']==proof['sha256'] for v in views):continue
                saved=dict(base=base,alternative=alt.model_dump(mode='json'),proof=proof,
                           authored=sha256(branch.folder/'pages'/sid/'authored.json'),
                           svg=sha256(branch.folder/'svg_output/001.svg'))
                token=stable_hash(saved)[:16];dest=root/token
                write_json(dest/'source.json',saved);shutil.copyfile(png,dest/'proof.png')
                visual=next((row.box for row in alt.layoutPlan.flow if 'photo' in row.newIds),None)
                views.append(dict(**proof,proofId=token,layout=name,
                    **({'photoSizePx':[round(x) for x in visual[2:]]} if visual else {}),
                    imageFile=str((dest/'proof.png').relative_to(tools.ctx.root)),
                    contractFeedback=feedback.get('contractFeedback',{})))
        if not views:raise ValueError('没有可用试排，请根据已保存蓝图自行构图：'+str(failures))
        write_json(root/'latest.json',dict(base=base,proofs=[v['proofId'] for v in views]))
        return dict(status='study_only',slideId=sid,blueprintRevision=revision,views=views,failures=failures,
                    inspect=guidance,next='看图后用 slideId、proofId、reason 选用一页，或保留原蓝图手写。本次未写入。')


def adopt(tools,unit,value,base,root,index,design):
    sid=value.slideId;token=value.proofId
    latest=read_json(root/'latest.json') if (root/'latest.json').is_file() else {}
    if latest.get('base')!=base or token not in latest.get('proofs',[]):
        raise ValueError('须选择当前页、当前蓝图最近一次试排的 proofId')
    saved=read_json(root/token/'source.json')
    if (stable_hash(saved)[:16]!=token or saved['base']!=base or
            sha256(root/token/'proof.png')!=saved['proof']['sha256']):
        raise ValueError('试排来源或实图已变化，未写页')
    if saved['proof']['overflow']:raise ValueError('该候选已实测越框，请选其他构图或手写')
    # Regenerate editable sources in isolation. Never paste a rendered screenshot into the deck.
    with TemporaryDirectory(dir=unit.folder) as tmp:
        branch,_=alternate(unit,Alternative.model_validate(saved['alternative']),tmp)
        if (sha256(branch.folder/'pages'/sid/'authored.json')!=saved['authored'] or
                sha256(branch.folder/'svg_output/001.svg')!=saved['svg']):
            raise ValueError('素材或试排源已变化，未写页')
        item,revision=branch.blueprint(sid)
        design['pages']=[item if p['slideId']==sid else p for p in design['pages']]
        feedback=read_json(tools.folder/'design-feedback.json')
        feedback[sid]=read_json(branch.folder/'design-feedback.json')[sid]
        copy_page(branch.folder,tools.folder,sid,1,index,item)
        write_json(tools.folder/'design-feedback.json',feedback)
        write_json(tools.folder/'design.json',design)
        receipt=dict(status='page_ready',slideId=sid,pageIndex=index,blueprintRevision=revision,
                     proofId=token,reason=value.reason,renderSha256=saved['proof']['sha256'])
        write_json(root/'choice.json',receipt)
        return receipt
