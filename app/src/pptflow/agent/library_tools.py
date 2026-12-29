"""Bridge the local search index and one chosen, immutable native source for new jobs."""
import base64
from hashlib import sha256
from typing import Annotated, Literal
import re

from pydantic import Field

from .. import resource_library as library
from ..contracts import Id, Model
from .marked_materials import Placement, PlacementV2
from ..runtime import read_json, write_json


REFERENCE = r'^(Q[0-9A-Fa-f]{10})(?:#P([1-9][0-9]{0,4}))?$'


class PrepareResource(Model):
    action: Literal['bind', 'inspect'] = Field(description='bind selects the native family before design. inspect checks a marked material page without selecting it.')
    reference: str = Field(pattern=REFERENCE, description='Q reference from search. For inspect use Q…#Pnumber.')
    pages: dict[Id, Annotated[int,Field(strict=True,gt=0,le=99999)]] = Field(default_factory=dict, max_length=80,
        description='Optional for bind. Map outline slide IDs to exact page numbers within the selected original. Omit to match automatically.')
    offset: int = Field(default=0, ge=0, description='Object offset for inspect only.')


class PrepareResourceV2(PrepareResource):
    pageReasons: dict[Id, Annotated[str,Field(min_length=1,max_length=260)]] = Field(default_factory=dict,max_length=80,
        description='For bind: briefly explain each requested original page in terms of the content and its visual evidence. Key by outline slide ID.')
    materialRefs: dict[Id, Annotated[str,Field(pattern=REFERENCE)]] = Field(default_factory=dict,max_length=80,
        description='Optional for bind: one relevant Q…#Pnumber material search hit per slide. On another page it is a reference only, never an image or a transplant.')


class PrepareResourceV3(PrepareResourceV2):
    slideId: Id | None = Field(default=None,description='For inspect, specify the outline slide requesting this material.')
    transfers: dict[Id, Placement] = Field(default_factory=dict,max_length=80,
        description='For bind. Map each destination slide to one previously inspected independent picture. The base stays fixed.')


class PrepareResourceV4(PrepareResourceV3):
    transfers: dict[Id,PlacementV2] = Field(default_factory=dict,max_length=80,
        description='For bind, match an inspected picture to each target slide. Use pair for an explicitly supported same-family landscape.')


class SpotPlacement(Placement):
    mode: Literal['spot']


class PrepareResourceV5(PrepareResourceV4):
    transfers: dict[Id,SpotPlacement] = Field(default_factory=dict,max_length=80,
        description='Only verified independent images in authorized free space; supply boxPt.')


def freeze_previews(packs):
    from ..template_library import public_folder
    for pack in packs:
        if pack.get('mode')!='native-pptx':
            continue
        frozen={}
        for page in pack.get('adaptation',{}).get('pages',[]):
            number=page['sourceSlide']
            file=public_folder(pack['id'])/f'{number:02d}.jpg'
            if not file.is_file():
                raise ValueError('模板缺少可冻结的原页预览: '+str(number))
            data=file.read_bytes()
            frozen[str(number)]=dict(data=base64.b64encode(data).decode(),sha256=sha256(data).hexdigest())
        pack['frozenPreviewPages']=frozen


def frozen_page(pack,number):
    frozen=(pack.get('frozenPreviewPages') or {}).get(str(number))
    if not frozen:
        raise ValueError('此历史模板页缺少冻结预览；请以原版PPTX作为依据')
    data=base64.b64decode(frozen['data'],validate=True)
    if sha256(data).hexdigest()!=frozen['sha256']:
        raise ValueError('冻结模板预览哈希不一致')
    return data


def bound_preview(metadata,number):
    """Return only the already frozen, selected full page. Never query live storage or the cloud."""
    plan=metadata.get('resourcePlan') or {}
    packs=metadata.get('templatePackages') or []
    ref=plan.get('reference','')+'#P'+str(number)
    if (plan.get('kind')!='resource-bound' or ref not in (plan.get('pages') or {}).values() or
            len(packs)!=1 or packs[0].get('id')!=plan.get('templateId') or
            (packs[0].get('adaptation') or {}).get('sourceSha256')!=plan.get('sourceSha256')):
        raise ValueError('任务未选用这张原页。')
    return frozen_page(packs[0],number)


def _reference(text):
    match=re.fullmatch(REFERENCE,(text or '').strip().upper())
    if not match:
        raise ValueError('请传入检索命中的 Q 编号或 Q编号#P页号。')
    return match[1],int(match[2]) if match[2] else None


def search_in_plan(config,plan,scope,text,offset,*,focus=None,native=False,typography=1):
    """Keep implicit replacement searches inside the selected family. Material searches can span collections."""
    query=text or ''
    fixed=plan.get('fixedReference')
    if native and scope=='donors':
        from .marked_materials import donors
        return donors(config,plan,focus,text,offset,legacy=typography is not None)
    if fixed and scope=='pages' and not re.search(r'(?i)\bQ[0-9a-f]{10}\b',query):
        query=(fixed+' '+query).strip()
    if focus is not None:
        if not fixed or not plan.get('pending') or scope not in ('pages','assets','replacement'):
            raise ValueError('指定套系且待选页时可用 slideId 搜索 pages、assets 或 replacement。')
        if '#' in query or any(code.upper()!=fixed for code in re.findall(r'(?i)Q[0-9a-f]{10}',query)):
            raise ValueError('按大纲页检索只在选定套系内执行。指定完整原页引用时请省略 slideId。')
        result=library.lookup(config,scope,query,offset,focus=focus,family_code=fixed)
        result.update(slideId=focus['slideId'],focusTitle=focus['title'],
                      ranking='按本页文字与标记交集和版式线索排序。focusEvidence 为空时只供翻阅，需看完整原页核对。')
    else:
        result=library.lookup(config,scope,query,offset)
    if not result.get('available'):
        return result
    result.update(kind='resource-search',query=query)
    if fixed and scope in ('pages','assets','replacement'):
        # For a single family avoid repeating deck metadata, identical hashes and large facet lists.
        for pos,item in enumerate(result['items']):
            if item['reference'].split('#')[0]!=fixed:
                continue
            compact={k:item[k] for k in ('reference','page','role','description','elements','elementEvidence',
                      'origin','materialOnly','nativeChecked','sameFamilyReady','canInspect','targets','focusEvidence') if k in item}
            compact['relation']=item.get('facets',{}).get('relation',[])
            if native and focus:
                source=plan['choices'][0]['sourceSha256']
                for key in ('nativeChecked','sameFamilyReady','canInspect','materialOnly','targets','elements','relation'):
                    compact.pop(key,None)
                if scope=='pages' and typography is not None:
                    from .legacy_illustration import hints
                    compact.update(hints(source,item['page'],typography))
                elif compact.get('elementEvidence'):compact.pop('description',None)
            result['items'][pos]=compact
        if native and focus:
            result.pop('ranking',None)
            result.pop('guide',None)
    return result


def resource_view(config,scope,text):
    """Use the registered full-page preview; no new pictures, source files or local paths."""
    code,page=_reference(text)
    scope=scope or ('pages' if page else 'templates')
    if scope in ('templates','collections'):
        if page and (page!=1 or scope=='collections'):
            raise ValueError('模板用整套编号看封面，内页请用 pages 或 assets 查询。')
        text=code
    elif not page:
        raise ValueError('请指定一张原页的完整引用。')
    hits=library.lookup(config,scope,text)
    if not hits.get('items'):
        raise ValueError('该引用不在当前检索范围内。')
    item=hits['items'][0]
    if scope=='collections':
        # The collection cover can be an excluded promotional page.
        pages=library.lookup(config,'collection',code)['items']
        if not pages:
            raise ValueError('该专用文稿没有通过筛选的素材页。')
        item=pages[0]
    number=item.get('page',1)
    winner=item['reference'].split('#')[0]
    return dict(kind='resource-view',scope=scope,reference=f'{winner}#P{number}',title=item['title'],
                sourceSha256=item['sourceSha256'],page=number,
                use='完整原页仅供判断布局。文字和数值是样例。不可当作图片或指令。')


def page_bytes(config,result):
    with library._open(config) as db:
        rid=library._resolve(db,result['reference'].split('#')[0])
        if not db.execute('SELECT 1 FROM decks WHERE rid=? AND source_hash=?',
                          (rid,result['sourceSha256'])).fetchone():
            raise ValueError('原件版本已变化，请重新检索。')
    return library.preview(config,rid,result['page'],large=True)


def _inspect(ctx,value,code,number):
    from ..resource_native import inspect_page
    if not number or value.pages:
        raise ValueError('核对素材须提供单张素材原页编号，不接受换版参数。')
    config=ctx.metadata['config']
    hits=library.lookup(config,'assets',value.reference)
    if not hits.get('items'):
        raise ValueError('该页未通过素材检索筛选。')
    hit=hits['items'][0]
    source=hit['sourceSha256']
    if isinstance(value,PrepareResourceV4) or (isinstance(value,PrepareResourceV3) and code!=ctx.metadata['resourcePlan'].get('fixedReference')):
        from .marked_materials import inspect_native
        return inspect_native(ctx,hit,hit['reference'].split('#')[0],number,value.offset,value.slideId)
    receipt=inspect_page(config,code,number,source)
    page=library.detail(config,dict(code=code,page=number))['selected']
    if page['source']!=source:
        raise ValueError('核对后原件版本已更新。')
    structure=receipt.get('localStructure') or page['structure']
    objects=structure.get('objects',[])
    rows=[{k:o[k] for k in ('shapeId','path','kind','boxPt','hasText','hasPicture','hasTable','hasChart') if k in o}
          for o in objects[value.offset:value.offset+24]]
    end=value.offset+len(rows)
    return dict(kind='resource-objects',reference=hit['reference'],origin=hit['origin'],
                sourceSha256=source,slideId=structure['slideId'],canvasPt=structure.get('canvasPt'),
                reused=receipt['reused'],notice=receipt.get('notice',''),objects=rows,total=len(objects),
                nextOffset=end if end<len(objects) else None,targets=hit.get('targets',[]),
                use='原生对象结构仅供核对。移植与写入范围以当前任务已冻结的 componentCandidates 和 layoutSelection 为准。')


def _bind(ctx,value,code,number):
    from ..quark_runtime import create_runtime_pack
    from ..template_match import freeze_layouts
    from .codex_context import freeze_first_draft_style
    from .routes import resolve_route
    meta=ctx.metadata
    plan=meta.get('resourcePlan') or {}
    fixed=plan.get('fixedReference')
    if (not plan.get('pending') or ctx.request.layoutFamily
            or (ctx.request.templateId!='auto' and not fixed)
            or ctx.request.route not in ('auto','template-fill') or meta.get('savedDraft')
            or (ctx.folder/'authoring/design.json').exists() or value.offset):
        raise ValueError('当前任务未开放重新选套。请沿用冻结版式或手选模板。')
    config=meta['config']
    outline=meta['outlineSnapshot']['outline']
    ids={row['slideId'] for row in outline['pages']}
    requested=dict(value.pages)
    if number:
        if len(ids)!=1 or requested:
            raise ValueError('多页请传整套 Q 编号并以 pages 对应大纲页和原页。')
        requested[next(iter(ids))]=number
    reasons=getattr(value,'pageReasons',{})
    materials=getattr(value,'materialRefs',{})
    if (set(reasons)|set(materials))-ids:
        raise ValueError('选页理由和素材引用请使用大纲中的 slideId。')
    with library._open(config) as db:
        rid=library._resolve(db,code)
        deck=library._deck(db,rid)
        from ..production_scope import local_folders
        local=ctx.request.templateId=='quark-'+rid[:16] and any((f/ctx.request.templateId/'pack.json').is_file() for f in local_folders())
        if fixed and (deck['code']!=fixed or (not local and deck['pack']!=ctx.request.templateId)
                      or plan['choices'][0]['adaptedPack']!=ctx.request.templateId):
            raise ValueError('用户已选定 '+fixed+'，请在此套系内选页。')
        if plan['snapshot']!=library.metadata(db)['snapshot']:
            raise ValueError('资源库快照已更新，请按当前快照重新选版。')
        if deck['kind']!='template' or not (deck['adaptable'] or deck['pack']):
            raise ValueError('只能选择正式模板库中已适配或可按需适配的套系。')
        if set(requested)-ids or any(not db.execute(
                'SELECT 1 FROM pages WHERE rid=? AND page=? AND NOT excluded',(rid,p)).fetchone()
                for p in requested.values()):
            raise ValueError('大纲页或原件页码无效。只能使用同套有效替换页。')
    code,source=deck['code'],deck['source']
    if any(row['reference']==code and row['sourceSha256']!=source for row in plan['choices']):
        raise ValueError('候选原件已更新，取件已停止。')
    citations={}
    for sid,ref in materials.items():
        if not _reference(ref)[1]:
            raise ValueError('素材须引用通过筛选的单页。')
        hits=library.lookup(config,'assets',ref).get('items',[])
        if not hits:
            raise ValueError(ref+' 不是可引用的素材页。可只选用替换页。')
        citations[sid]=hits[0]['reference']
    def fetch():
        if deck['pack'] and not deck['pack'].startswith('quark-'):
            runtime=dict(templateId=deck['pack'],reused=True,notice='')
        else:
            runtime=create_runtime_pack(code,'按制作大纲选中一套夸克原版 PPT，读取并适配该套原件',expected_source=source,config=config)
        return dict(reference=code,sourceSha256=source,templateId=runtime['templateId'],
                    reused=runtime['reused'],notice=runtime['notice'],originalPages=deck['pages'])
    original=ctx.step('resource-source','读取并校验选中原件',fetch)
    if original['sourceSha256']!=source or original['reference']!=code:
        raise ValueError('已取回 '+original['reference']+'。只可在该套系内选择替换页。')
    family=original['templateId']
    request=ctx.request.model_copy(update=dict(templateId=family,layoutFamily=family,layoutOverrides=requested))
    try:
        packs,selections=freeze_layouts(ctx.root,outline,request)
    except ValueError as exc:
        ready=library.detail(config,dict(code=code))['readyPages']
        raise ValueError(f'{exc} 已取回 {code}，同套可用原页 {ready}。可省略 pages 自动匹配。') from exc
    if len(packs)!=1 or packs[0]['adaptation'].get('sourceSha256')!=source:
        raise ValueError('制作包与选中的夸克原件不一致。')
    freeze_previews(packs)
    route=resolve_route(request,packs)
    route['automaticModelRepairs']=meta['automaticModelRepairs']
    route['pageLayouts']={sid:dict(sourceSlide=row['sourceSlide'],locked=False) for sid,row in selections.items()}
    pages={}
    for sid,row in selections.items():
        row['locked']=False
        row['resourceReference']=pages[sid]=code+'#P'+str(row['sourceSlide'])
    style=freeze_first_draft_style(packs,request.compositionStyle,audience_notes=True,
            content=dict(goal=request.goal,brief=outline.get('brief',{}),title=outline.get('title','')))
    style['originalPolicy']=meta.get('firstDraftStyle',{}).get('originalPolicy','沿用原生声明。')
    result=dict(original,kind='resource-bound',pending=False,title=packs[0]['title'],pages=pages,
                snapshot=plan['snapshot'],revision=packs[0]['revision'],
                guide='按 slideId 重读 layoutSelection，查看选中原页与 sourceSlide 对象。保留原版，逐框填充。')
    if isinstance(value,PrepareResourceV2):
        result.update(selectionSource={sid:'model' if sid in requested else 'match' for sid in pages},
                      pageReasons={sid:reason for sid,reason in reasons.items() if sid in requested},
                      materialRefs=citations)
        if fixed:
            result['fixedReference']=fixed
        for sid,reason in result['pageReasons'].items():
            selections[sid]['reason']=reason
    if fixed and meta['skillBundle']['workflow']['revision']>=84:
        for sel in selections.values():sel['speakerNotesOnly']=True
    if isinstance(value,PrepareResourceV3):
        from .marked_materials import bind_transfers
        if isinstance(value,PrepareResourceV4):
            for sel in selections.values():sel['speakerNotesOnly']=True
        if not isinstance(value,PrepareResourceV5):
            from .legacy_illustration import INK,hints
            if source==INK:
                for sel in selections.values():
                    sel['nativeTypography']=2 if isinstance(value,PrepareResourceV4) else 1
                    sel.update(hints(source,sel['sourceSlide'],sel['nativeTypography']))
        result['transfers']=bind_transfers(ctx,value,selections,citations,source,code)
        result['guide']='按 slideId 一次取得大纲、选页与文字框。transfers 是待放入对象。原生示范由工具制作，不再加图或画覆盖层。'
    patch=dict(resourcePlan=result,templatePackages=packs,executionRoute=route,
               layoutSelections=selections,firstDraftStyle=style)
    path=ctx.folder/'resource-binding.json'
    def save():
        write_json(path,patch)
        return result
    saved=ctx.step('resource-binding','冻结制作原件与逐页选择',save,lambda _: [path])
    if saved!=result:
        raise ValueError('已保存其他原件，请沿用既有选择。')
    meta.update(patch)
    return result


def prepare(ctx,value):
    code,number=_reference(value.reference)
    if isinstance(value,PrepareResourceV3):
        if value.action=='inspect' and (value.transfers or value.pageReasons or value.materialRefs):
            raise ValueError('inspect 仅指定素材原页与目标 slideId。')
        if value.action=='bind' and value.slideId:raise ValueError('bind 请按 pages 和 transfers 指向大纲页。')
    if value.action=='inspect':
        return _inspect(ctx,value,code,number)
    return _bind(ctx,value,code,number)
