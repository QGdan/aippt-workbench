"""Search marked pages, then borrow complete embedded pictures with reversible source evidence."""
from hashlib import sha256
from io import BytesIO
import re
from typing import Annotated, Literal

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pydantic import Field

from .. import resource_library as library
from ..contracts import Model
from ..office_bridge import walk_native_shapes
from ..runtime import read_json, write_bytes, write_json


class Placement(Model):
    objectKey: str = Field(pattern='^m[0-9a-f]{24}$',description='Exact transferable objectKey returned by inspect.')
    mode: Literal['spot','steps','comparison'] = Field(description='spot fits the complete image in a free box. steps and comparison require an explicitly supported layout.')
    boxPt: list[Annotated[float,Field(ge=0,allow_inf_nan=False)]] | None = Field(default=None,min_length=4,max_length=4,
        description='spot only. [x,y,width,height] in destination points. Keep text and significant imagery clear.')


# Search aliases expand the marked noun. The outline supplies relevance, never editing rights.
_ALIASES=(('小舟','墨舟','渔舟','船','舟','渔船','游船','扁舟','帆船'),('荷花','莲花','荷叶','莲叶'),
          ('飞鸟','鸟群','候鸟','鸟'),('树木','松树','树枝','树'),('柱状图','条形图','柱图','条图'),
          ('折线图','趋势图','折线'),('时间轴','时间线','里程碑'),('流程','过程','步骤'))


class PlacementV2(Placement):
    mode: Literal['spot','steps','comparison','pair'] = Field(
        description='Use pair only on a declared split layout, with a verified panoramic picture from another page of this family.')


def donors(config,plan,focus,text,offset):
    if not focus or not plan.get('fixedReference') or not plan.get('pending'):
        raise ValueError('请在选页前传入 slideId 和要查找的独立元素名称。')
    words=re.findall(r'[\w\u3400-\u9fff]+',(text or '').strip().lower())[:6]
    if not words or any(len(w)>32 for w in words):
        raise ValueError('跨套检索请用具体名词，风格可加在名词前。')
    synonyms=next((group for group in _ALIASES if any(k in w for k in group for w in words)),None)
    wanted=list(synonyms or words)
    if not synonyms:
        wanted+=list(dict.fromkeys(re.sub(r'^(水墨|国画|中国风|手绘|矢量|独立|透明|简约)','',w) for w in words))
        wanted=[w for w in dict.fromkeys(wanted) if w]
    tests=' OR '.join('instr(lower(a.element_note),?)>0' for _ in wanted)
    with library._open(config) as db:
        rid=library._resolve(db,plan['fixedReference'])
        if library.metadata(db)['snapshot']!=plan['snapshot']:raise ValueError('素材索引已更新，请重新打开任务。')
        rows=db.execute("""SELECT p.id,p.page,p.summary,a.element_note,a.origin,a.asset_grade,
                    p.rid,p.native,EXISTS(SELECT 1 FROM native_objects n WHERE n.rid=p.rid
                      AND n.page=p.page AND n.kind='PICTURE') AS picture
                    FROM assets a JOIN pages p ON p.id=a.page_id JOIN decks d ON d.rid=p.rid
                    WHERE p.rid<>? AND d.adaptable AND d.kind IN ('collection','template')
                      AND (NOT p.excluded OR p.asset_only) AND (""" + tests + ')',(rid,*wanted)).fetchall()
    ranks={i:(s,k) for i,s,k,_ in library._rank_page_labels(rows,focus,'assets')}
    ranked=[]
    for r in rows:
        if r['native'] and not r['picture']:continue
        hints=r['element_note'] or ''
        score,terms=ranks[r['id']]
        noun=[k for k in wanted if k in hints.lower()]
        if not noun:continue
        if any(k in hints for k in words):score+=3
        if '墨' in (text or '') and '墨' in hints:score+=3
        score+=min(2,r['asset_grade'] or 0)
        key='Q'+r['rid'][:10].upper()+'#P'+str(r['page'])
        ranked.append((-r['picture'],-score,key,dict(reference=key,origin=r['origin'],elementEvidence=hints[:145],
                 focusEvidence=list(dict.fromkeys(noun+terms))[:5],nativeChecked=bool(r['picture']),
                 description=(r['summary'] or '')[:95])))
    items=[row[-1] for row in sorted(ranked)]
    end=offset+6
    return dict(available=True,kind='resource-search',scope='donors',slideId=focus['slideId'],
                focusTitle=focus['title'],query=text,offset=offset,total=len(items),
                nextOffset=end if end<len(items) else None,items=items[offset:end],
                guide='跨套标记命中。nativeChecked 只说明有原生图片。先看完整原页，再 inspect 确认具体可用对象。')


def _key(ref,source,path,digest):
    return 'm'+sha256('|'.join([ref,source,path,digest]).encode()).hexdigest()[:24]


def _embedded(slide,width,height):
    for shape,path,_,box in walk_native_shapes(slide.shapes):
        if shape.shape_type!=MSO_SHAPE_TYPE.PICTURE or not box:continue
        x,y,w,h=box
        if w<=0 or h<=0 or w*h>width*height*.72 or x+w<=0 or y+h<=0 or x>=width or y>=height:continue
        crop=[shape.crop_left,shape.crop_top,shape.crop_right,shape.crop_bottom]
        if shape.rotation or min(crop)<0 or crop[0]+crop[2]>.7 or crop[1]+crop[3]>.7:continue
        # Preserve the original srcRect/biLevel as native settings, never render or crop a bitmap.
        el=shape._element
        if (el.xpath('./p:blipFill/a:blip/@r:link|./p:blipFill/a:blip/*[not(self::a:extLst or self::a:biLevel)]')
                or el.xpath('./p:spPr/a:custGeom|./p:spPr/a:prstGeom[@prst!="rect"]')
                or el.xpath('./p:spPr/a:xfrm[@flipH="1" or @flipV="1"]')):continue
        try:
            img=shape.image
            if img.ext not in ('png','jpg','jpeg'):continue
            pw,ph=img.size
        except (ValueError,KeyError,OSError):continue
        visible=[pw*(1-crop[0]-crop[2]),ph*(1-crop[1]-crop[3])]
        threshold=el.xpath('./p:blipFill/a:blip/a:biLevel/@thresh')
        if max(visible)<120 or min(visible)<36 or not .8 < (visible[0]/visible[1])/(w/h) < 1.25:continue
        yield dict(shapeId=shape.shape_id,path='/'.join(map(str,path)),boxPt=[round(n,2) for n in box],
                   pixels=[pw,ph],sourceCrop=crop,biLevel=int(threshold[0]) if threshold else None,
                   mediaSha256=sha256(img.blob).hexdigest(),format=img.ext),img.blob


def inspect_native(ctx,hit,code,number,offset,slide_id):
    from ..quark_runtime import component_original
    from ..resource_native import inspect_page
    meta=ctx.metadata
    plan=meta.get('resourcePlan') or {}
    if slide_id and slide_id not in {r['slideId'] for r in meta['outlineSnapshot']['outline']['pages']}:
        raise ValueError('请使用当前大纲中的 slideId。')
    source=hit['sourceSha256']
    config=meta['config']
    with library._open(config) as db:
        rid=library._resolve(db,code)
        snapshot=library.metadata(db)['snapshot']
        if snapshot!=plan['snapshot']:raise ValueError('素材索引已更新，请重新检索。')
        slide_no=db.execute('select slide_id from pages where rid=? and page=?',(rid,number)).fetchone()[0]
    raw,notice,origin=component_original(rid,source,snapshot)
    receipt=inspect_page(config,code,number,source)
    ppt=Presentation(BytesIO(raw))
    slide=ppt.slides[number-1]
    if slide.slide_id!=slide_no or len(ppt.slides)!=hit['pages'] or sha256(raw).hexdigest()!=source:
        raise ValueError('原件与素材页索引不一致。')
    canvas=[ppt.slide_width.pt,ppt.slide_height.pt]
    folder=ctx.folder/'materials'
    records=[]
    ref=hit['reference']
    for item,blob in _embedded(slide,*canvas):
        key=_key(ref,source,item['path'],item['mediaSha256'])
        info=dict(item,objectKey=key,reference=ref,sourceSha256=source,origin=origin,snapshot=snapshot)
        if offset<=len(records)<offset+12:
            folder.mkdir(exist_ok=True)
            file=folder/(key+'.json')
            if not file.is_file():
                write_bytes(folder/(key+'.bin'),blob)
                write_json(file,info)
        records.append({k:info[k] for k in ('objectKey','shapeId','boxPt','pixels','format')})
    end=offset+12
    return dict(kind='resource-objects',reference=ref,origin=hit['origin'],slideId=slide_id,
                sourceSha256=source,canvasPt=canvas,sourceOrigin=origin,reused=receipt['reused'],
                notice=notice or receipt.get('notice',''),transferable=records[offset:end],
                total=len(records),nextOffset=end if end<len(records) else None,
                use='按原页和 boxPt 对照后用 objectKey。完整媒体无法匹配目标时不借用。'
                    if records else '没有可独立使用的原图。整页背景、复杂特效和小图不提供。')


def material_bytes(folder,placement):
    key=placement['objectKey']
    if not re.fullmatch('m[0-9a-f]{24}',key):raise ValueError('无效的素材对象。')
    blob=(folder/(key+'.bin')).read_bytes()
    if (sha256(blob).hexdigest()!=placement['mediaSha256'] or
        _key(placement['reference'],placement['sourceSha256'],placement['path'],placement['mediaSha256'])!=key):
        raise ValueError('素材与核对回执不一致。')
    return blob


def bind_transfers(ctx,value,selections,citations,source,code):
    from .native_illustration import variants
    plan=ctx.metadata['resourcePlan']
    result={}
    for sid,choice in value.transfers.items():
        file=ctx.folder/'materials'/(choice.objectKey+'.json')
        if sid not in selections or not file.is_file():
            raise ValueError('请核对目标页，并先 inspect 所需的素材原页取得 objectKey。')
        item=read_json(file)
        ref=item['reference']
        row=selections[sid]
        hits=library.lookup(ctx.metadata['config'],'assets',ref)['items']
        same_family=ref.split('#')[0]==code and item['sourceSha256']==source
        pair=choice.mode=='pair'
        if (same_family!=pair or (not pair and (ref.split('#')[0]==code or item['sourceSha256']==source))
                or not hits or
                hits[0]['sourceSha256']!=item['sourceSha256'] or plan['snapshot']!=item['snapshot']
                or citations.get(sid,ref)!=ref or item['objectKey']!=choice.objectKey):
            raise ValueError('pair 使用本套其他原页的大图。其他移植方式使用已核对的跨套素材。')
        material_bytes(file.parent,item)
        if choice.mode=='spot':
            if not choice.boxPt or min(choice.boxPt[2:])<8:raise ValueError('spot 需写明有效的 boxPt。')
        elif choice.boxPt or choice.mode not in variants(source,row['sourceSlide'],row.get('nativeTypography',1)):
            raise ValueError('请换用有此示范能力的原页，或使用 spot 和留白位置。')
        if pair:
            from .native_illustration import check_panorama
            check_panorama(item,row['sourceSlide'])
        citations[sid]=ref
        placement=dict(item,mode=choice.mode,boxPt=choice.boxPt,sourceBoxPt=item['boxPt'])
        row['materialPlacement']=placement
        result[sid]={k:placement[k] for k in ('reference','objectKey','shapeId','mode','boxPt','mediaSha256','origin') if k in placement}
    return result


def verify_transfers(deck_file,targets,pages):
    """Count pictures on the delivered slide, not search hits or loose files in ppt/media."""
    ppt=Presentation(deck_file)
    checks={}
    for i,page in enumerate(pages):
        sid=page['slideId']
        item=(targets.get(sid) or {}).get('materialPlacement')
        if not item:continue
        count=2 if item['mode']=='comparison' else 1
        ids=[]
        for shape,_,_,_ in walk_native_shapes(ppt.slides[i].shapes):
            if shape.shape_type!=MSO_SHAPE_TYPE.PICTURE:continue
            if (shape.name=='原件 '+item['reference']+' · '+str(item['shapeId'])
                    and sha256(shape.image.blob).hexdigest()==item['mediaSha256']):
                ids.append(shape.shape_id)
        checks[sid]=dict(reference=item['reference'],sourceShapeId=item['shapeId'],mediaSha256=item['mediaSha256'],
                         mode=item['mode'],pictureIds=ids,verified=len(ids)==count)
    return checks
