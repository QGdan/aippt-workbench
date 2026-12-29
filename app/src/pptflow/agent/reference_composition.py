"""Compile frozen case references and actual content into editable PowerPoint candidates."""
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from lxml import etree as E
from PIL import Image
from pydantic import Field
from .routes import PRESENTATION_REVISION
from ..contracts import Model
from ..runtime import read_json, write_json, sha256
from .design_space import content, comparable, measure
from .native_workspace import NativeObject
from .page_gallery import Alternative, alternate, snapshot, relationship
from .upstream_studio import assets_context


class Part(Model):
    kind: Literal['image','icon','preset','chart','table']
    ref: str = Field(min_length=1, max_length=160, description='Registered assetId, catalog icon/preset name or dataset ID')
    weight: int = Field(default=1, ge=1, le=8)
    chartType: Literal['column','line'] = 'column'


class Recipe(Model):
    caseId: str = Field(pattern=r'^(?:[1-9]|10|11)$')
    parts: list[Part] = Field(default_factory=list, max_length=6)
    arrangement: Literal['auto','across','down'] = 'auto'
    emphasis: str | None = Field(default=None, description='One existing bN to emphasize')
    share: int | None = Field(default=None, ge=28, le=70, description='Percent of available space for visual components')
    order: list[str] = Field(default_factory=list, description='Optional complete permutation of bN IDs')


class Compose(Model):
    concept: Recipe | None = None
    contrast: Recipe | None = None
    reviseFrom: str | None = Field(default=None,pattern='^[a-f0-9]{16}$')
    issue: str | None = Field(default=None,min_length=1,max_length=400)
    adjust: Literal['space','hierarchy','visual','structure'] | None = None


class StudioRecipe(Recipe):
    structure: Literal['case','stack','grid','orbit','timeline','asymmetric'] = 'case'
    style: str = 'inherit'
    plate: str | None = None
    badge: str | None = None


class StudioCompose(Compose):
    concept: StudioRecipe | None = None
    contrast: StudioRecipe | None = None


class ArtRecipe(StudioRecipe):
    harmonize: bool = Field(default=False,description='Apply the language colors to native cluster fills')
    clusters: dict[str,str] = Field(default_factory=dict,description='Map selected bN to a frozen native group ID')
    language: str | None = Field(default=None,description='Optional visual language case ID, independent of layout caseId')


class ArtCompose(StudioCompose):
    removeClusters: list[str] = Field(default_factory=list,description='On revision remove only these bN decorations')
    adjust: Literal['space','hierarchy','visual','structure','harmonize','simplify'] | None = None
    concept: ArtRecipe | None = None
    contrast: ArtRecipe | None = None


class GuidedRecipe(ArtRecipe):
    focusPhrase: str | None = Field(default=None,min_length=1,max_length=60)
    focusWidth: int | None = Field(default=None,ge=30,le=50)


class GuidedCompose(ArtCompose):
    concept: GuidedRecipe | None = None
    contrast: GuidedRecipe | None = None


class BandedRecipe(GuidedRecipe):
    bands: list[list[str]] = Field(default_factory=list,description='Grid rows of one to three bN IDs in reading order. Cover each item once.')
    equalColumns: bool = False


class BandedCompose(GuidedCompose):
    concept: BandedRecipe | None = None
    contrast: BandedRecipe | None = None


class IntegratedRecipe(BandedRecipe):
    imageLinks: dict[str,str] = Field(default_factory=dict,description='Map a grid band item bN to one registered source photo assetId')


class IntegratedCompose(BandedCompose):
    concept: IntegratedRecipe | None = None
    contrast: IntegratedRecipe | None = None


class SceneRecipe(IntegratedRecipe):
    sceneAnchor: Literal['auto','left','center','right'] | None = Field(
        default=None,description='Layer exactly two images in order: backdrop, transparent subject. Omit to keep them separate.')


class SceneCompose(IntegratedCompose):
    concept: SceneRecipe | None = None
    contrast: SceneRecipe | None = None


class FreeRecipe(SceneRecipe):
    freeScene: bool = False
    subjectShare: int = Field(default=34,ge=20,le=55,description='Right-side width for a foreground rising from a footer')
    photoFinish: Literal['clean','soft','shadow','both'] = 'clean'


class FreeCompose(SceneCompose):
    concept: FreeRecipe | None = None
    contrast: FreeRecipe | None = None
    adjust: Literal['space','hierarchy','visual','structure','harmonize','simplify',
                    'confine','extend','cleanEdges','soften'] | None = None


class ContourRecipe(FreeRecipe):
    wrapContour: bool = Field(default=False,description='Flow stack text beside the actual scene silhouettes')
    middleImage: str | None = Field(default=None,min_length=1,description='Transparent middle layer asset ID')


class ContourCompose(FreeCompose):
    concept: ContourRecipe | None = None
    contrast: ContourRecipe | None = None
    adjust: Literal['space','hierarchy','visual','structure','harmonize','simplify',
                    'confine','extend','cleanEdges','soften','wrap','straighten'] | None = None


class DirectedRecipe(ContourRecipe):
    sceneSide: Literal['left','center'] | None = None
    splitAfter: int | None = Field(default=None,ge=1)
    groundPct: int = Field(default=8,ge=0,le=40)
    lightFrom: Literal['left','right'] | None = None


class DirectedCompose(ContourCompose):
    concept: DirectedRecipe | None = None
    contrast: DirectedRecipe | None = None


class JointRecipe(DirectedRecipe):
    evidenceRef: str | None = Field(default=None,min_length=1,description='Mapped dataset ID for joint scene and evidence')
    plot: Literal['column','line'] = 'column'
    pairWith: Literal['chart','scene'] = 'chart'
    contact: bool = False


class JointCompose(DirectedCompose):
    concept: JointRecipe | None = None
    contrast: JointRecipe | None = None


class ModularRecipe(JointRecipe):
    modular: bool = False
    metrics: dict[str,str] = Field(default_factory=dict,description='bN to exact highlighted phrase with units')
    plotByRef: dict[str,Literal['line','column','table']] = Field(default_factory=dict)
    tracks: list[list[str]] = Field(default_factory=list,description='Columns of bN and pN in reading order')
    alternateLayout: bool = False
    sharedScale: bool = False
    spanKey: str | None = Field(default=None,description='Optional full-width item outside tracks')
    spanBelow: bool = False


class ModularCompose(JointCompose):
    concept: ModularRecipe | None = None
    contrast: ModularRecipe | None = None


def references(book, page, guide):
    cases = book['rules'][guide['relation']][1].split()
    matches = [n for n in cases if book['cases'][n]==guide['reference']]
    available = comparable(content(page))
    ranked = {}
    for n in matches + cases + list(book['patterns']):
        layout, _, lesson = book['patterns'][n]
        if layout=='matrix' and not available:
            continue
        if layout=='columns' and len(page.get('bullets',[]))<2:
            continue
        ranked.setdefault(layout,dict(caseId=n,layout=layout,lesson=lesson))
    return list(ranked.values())


def split(box, weights, across, gap=20):
    x,y,w,h = box
    length = (w if across else h) - (len(weights)-1)*gap
    if length <= 0:
        raise ValueError('槽位不足，减少同排组件或改变结构')
    cursor = 0
    for i,weight in enumerate(weights):
        start = round(cursor*length/sum(weights))
        cursor += weight
        size = round(cursor*length/sum(weights))-start
        offset = start+i*gap
        yield [x+offset,y,size,h] if across else [x,y+offset,w,size]


def compile_page(tools, recipe, design, assets, *, resolved=None):
    page = tools.pages[0]
    bp = design['pages'][0]['blueprint']
    book = tools.knowledge
    mode,default,lesson = book['patterns'][recipe.caseId]
    rows = content(page)
    if not rows and not recipe.parts:
        raise ValueError('无正文，请选择主视觉素材或手写封面')
    if any(p.kind in ('icon','preset') for p in recipe.parts):
        from .native_workspace import object_catalog
        catalog = object_catalog()
        for part in recipe.parts:
            if part.kind in ('icon','preset') and part.ref not in catalog[part.kind+'s']:
                raise ValueError('请选用组件目录中的名称 '+part.ref)
    by_id = {r['id']:r for r in rows}
    if isinstance(recipe,BandedRecipe) and recipe.bands:
        order = [key for group in recipe.bands for key in group]
        if recipe.structure!='grid' or any(not 1<=len(group)<=3 for group in recipe.bands):
            raise ValueError('bands 只用于 grid，每行安排一到三个要点')
        if sorted(order)!=sorted(by_id) or (recipe.order and order!=recipe.order):
            raise ValueError('行组须完整保留每个要点一次，且与指定读序一致')
        rows = [by_id[k] for k in order]
    if recipe.order:
        if sorted(recipe.order)!=sorted(by_id):
            raise ValueError('order 必须完整保留每个要点一次')
        rows = [by_id[k] for k in recipe.order]
    if recipe.emphasis and recipe.emphasis not in by_id:
        raise ValueError('强调对象必须来自当前大纲')
    studio = isinstance(recipe,StudioRecipe)
    modular = getattr(recipe,'modular',False)
    if isinstance(recipe,ModularRecipe) and not modular and (recipe.metrics or recipe.tracks or recipe.plotByRef or recipe.spanKey or recipe.sharedScale):
        raise ValueError('metrics、tracks、plotByRef 需要 modular=true')
    custom = studio and (recipe.structure!='case' or recipe.plate or recipe.badge or getattr(recipe,'clusters',{}))
    if custom and not rows:
        raise ValueError('构图需要正文要点')
    if custom and recipe.structure=='case' and not modular:
        raise ValueError('使用部件时请显式指定 stack、grid 或关系构图')
    if custom and recipe.structure=='asymmetric' and not recipe.emphasis:
        raise ValueError('主次构图需要明确指定 emphasis')
    if not modular and not custom and mode=='matrix' and not comparable(rows):
        raise ValueError('按维度核对需要同名字段，不能补造缺失值')
    sid = page['slideId']
    hybrid = tools.ctx.metadata.get('layoutSelections',{}).get(sid,{}).get('hybridBackground')
    palette = design['palette']
    if studio:
        from .layout_system import style_for, arrange
        book,palette,rule = resolved or style_for(book,recipe,palette,hybrid or bp.get('backgroundRef'))
    ink = palette['body']
    accent = palette['accent']
    canvas = E.Element('svg', xmlns='http://www.w3.org/2000/svg',width='1280',height='720',viewBox='0 0 1280 720')
    if not hybrid and not bp.get('backgroundRef'):
        E.SubElement(canvas,'rect',width='1280',height='720',fill=palette['background'])
    flow, objects, needs = [], [], []
    if isinstance(recipe,IntegratedRecipe):
        from .visual_rhythm import linked_images
        linked_images(recipe,assets,needs,book)
    def group(key, box, role, ids, priority):
        flow.append(dict(role=role,newIds=[key],box=box,priority=priority,contentIds=ids))
        return E.SubElement(canvas,'g',id=key,transform=f'translate({box[0]} {box[1]})')

    def fit_text(text, role, width):
        # PPTX text frames include extra horizontal room beyond ink advance.
        available = (width-12)/1.12
        fit = measure(book,text,role,available)
        if isinstance(recipe,ArtRecipe) and fit['status']=='measured' and len(fit['lines'])>1:
            lines = fit['lines']
            if len(lines[-1])*2<len(lines[-2]):
                for fraction in (.74,.82,.90,.95):
                    trial = measure(book,text,role,available*fraction)
                    if len(trial['lines'])==len(lines) and len(trial['lines'][-1])>len(lines[-1]):
                        return trial
        return fit

    def draw(node, text, role, box, color):
        x,y,w,h = box
        fit = fit_text(text,role,w)
        if fit['status']!='measured' or fit['minWidth']>w-12 or fit['height']>h-6:
            raise ValueError('当前框无法按实测字级容纳 '+text[:30]+'，调整 share、组件或参考案例')
        px = fit['pt']*4/3
        step = px*book['spacing']['leading']
        top = y+(h-fit['height'])/2
        for i,line in enumerate(fit['lines']):
            label = E.SubElement(node,'text',x=str(x+6),y=f'{top+i*step+px:.1f}',fill=color)
            label.attrib.update({'font-family':book['family'],'font-size':f'{px:.2f}',
                                 'font-weight':'normal' if role=='body' else 'bold'})
            label.text=line

    language = book.get('language')
    share = recipe.share or (language['share'] if language else default)
    guided = isinstance(recipe,GuidedRecipe)
    if getattr(recipe,'focusPhrase',None) and (recipe.structure!='asymmetric' or not recipe.emphasis):
        raise ValueError('重点短语要求 asymmetric 和 emphasis')
    space = [64,48,1152,624]
    if studio:
        margin = book['spacing']['margin']
        space = [margin,margin,1280-2*margin,720-2*margin]
    joint = getattr(recipe,'evidenceRef',None)
    if getattr(recipe,'contact',False) and not recipe.sceneAnchor:
        raise ValueError('接触影需要独立场景')
    side = getattr(recipe,'sceneSide',None)
    visuals = None
    side_title = guided and recipe.parts and not rows and mode=='rows'
    if modular:
        side_title = False
    elif side_title:
        gutter = book['spacing']['gutter']
        space,visuals = split(space,[100-share,share],True,gutter)
    elif recipe.parts and mode=='feature' and not side and not joint:
        space,visuals = split(space,[100-share,share],True,40)
    title_role = 'cover' if (hybrid or {}).get('layeredCover') else 'title'
    title_h = fit_text(bp['headline'],title_role,space[2]-(38 if language and language['mark']!='rule' else 0))
    if title_h['status']!='measured':
        raise ValueError('缺少试排字体')
    height = max(88,round(title_h['height'])+20)
    if studio:
        # Office includes extra descender room below the final baseline.
        height = max(height,round(title_h['height']+title_h['pt']*.82))
    if language and language['mark']=='rule':
        height += 2*rule
    title = [space[0],space[1],space[2],height]
    if side_title:
        title[1] += (space[3]-height)//2
    gutter = book['spacing']['gutter'] if guided else 24
    area = [space[0],space[1]+height+gutter,space[2],space[3]-height-gutter]
    if area[3]<50:
        raise ValueError('标题区不足，请更换参考结构')
    if modular:
        if hybrid or bp.get('backgroundRef'):
            raise ValueError('自由组合需新建画布，不覆盖保护背景')
    if joint:
        from .joint_layout import allocate
        if hybrid or bp.get('backgroundRef') or len(recipe.parts)!=2 or recipe.parts[0].ref not in assets:
            raise ValueError('数据与场景协同排版需要新建页、环境和透明主体')
        data = next((d for d in tools.effective_spec()['datasets'] if d['datasetId']==joint),None)
        with Image.open(assets[recipe.parts[0].ref]['path']) as back:
            aspect = back.width/back.height
        boxes,lead,rows = allocate(area,rows,recipe,data,book,fit_text,split,ink,accent,aspect)
        visuals,area = boxes['scene'],boxes['copy']
    if side:
        if recipe.freeScene or not recipe.sceneAnchor:
            raise ValueError('左侧与居中场景需 sceneAnchor，关闭 freeScene 以保留完整题头')
        width = round(area[2]*share/100)
        offset = (area[2]-width)//2 if side=='center' else 0
        visuals = [area[0]+offset,area[1],width,area[3]]
    if isinstance(recipe,DirectedRecipe):
        if recipe.splitAfter and side!='center':
            raise ValueError('splitAfter 只适用于居中场景')
        if not recipe.sceneAnchor and (recipe.lightFrom or recipe.groundPct!=8):
            raise ValueError('光向及落点需要场景')
        if recipe.lightFrom and recipe.photoFinish not in ('shadow','both'):
            raise ValueError('光向需要开启 shadow 或 both')
    if recipe.parts and not visuals and not modular:
        if not rows:
            visuals = area
        elif mode=='rows':
            area,visuals = split(area,[100-share,share],True,gutter if guided else 36)
        else:
            area,visuals = split(area,[100-share,share],False,gutter)
    extension = None
    if isinstance(recipe,FreeRecipe):
        if not recipe.sceneAnchor and (recipe.freeScene or recipe.photoFinish!='clean'):
            raise ValueError('跨区和图层处理需要 sceneAnchor')
        if recipe.freeScene:
            from .scene_finish import negotiate
            extension = negotiate(recipe,title,area,visuals,hybrid or bp.get('backgroundRef'),
                                  fit_text,title_role,bp['headline'],(language or {}).get('mark'),gutter)
    wrap = getattr(recipe,'wrapContour',False)
    early = isinstance(recipe,ContourRecipe) and recipe.sceneAnchor
    if getattr(recipe,'middleImage',None) and not early:
        raise ValueError('中景需要 sceneAnchor')
    if (wrap or side) and (not early or not visuals or recipe.structure!='stack' or recipe.clusters
                 or recipe.badge or recipe.plate or recipe.imageLinks or hybrid or bp.get('backgroundRef')
                 or (not side and visuals[0]+(extension or {}).get('lane',0)<area[0]+area[2])):
        raise ValueError('轮廓排版需要新建页、纯文本 stack 和独立主体通道')
    if early and not modular:
        from .scene_layers import scene
        book['scenePlan'] = scene(recipe,assets,visuals,group,needs,extension)
    image_lead=bool((tools.ctx.metadata.get('artDirection') or {}).get('pages',{}).get(sid,{}).get('kind')=='scene'
                    and visuals and not early and len(recipe.parts)==1 and recipe.parts[0].kind=='image')
    node = group('subject',title,'标题',['title'],'support' if image_lead else 'primary')
    title_box = [0,0,*title[2:]]
    if language:
        from .layout_system import headline
        title_box = headline(node,title,book,accent,rule)
    draw(node,bp['headline'],title_role,title_box,ink)
    if modular:
        from .modular_layout import compose as compose_modules
        datasets = {d['datasetId']:d for d in tools.effective_spec()['datasets']}
        compose_modules(recipe,area,rows,assets,datasets,book,group,fit_text,draw,split,ink,accent,rule,
                        needs,objects,canvas,flow)
        rows = []
    if joint:
        from .art_direction import spotlight
        metric = boxes['metric']
        node = group('metric',metric,'关键数字',[lead['id']],'support')
        spotlight(node,lead,recipe.focusPhrase,[12,6,metric[2]-24,metric[3]-12],book,fit_text,draw,ink,accent)
        cx,cy,cw,ch = boxes['chart']
        objects.append(NativeObject(id='proofChart',kind='chart',box=dict(x=cx,y=cy,w=cw,h=ch),
                                    fill=accent,dataRef=joint,chartType=recipe.plot))
        flow.append(dict(role='chart',newIds=['proofChart'],box=boxes['chart'],priority='support'))
        E.SubElement(canvas,'g',{'data-workbench-object':'proofChart'})
        needs.append('chart '+joint)
    if rows:
        if side:
            column = visuals[0]-area[0]-gutter
        elif wrap:
            column = area[2]
            area[2] = visuals[0]+visuals[2]-area[0]
        node = group('evidence',area,'要点与限定',[r['id'] for r in rows],'support')
        base = [0,0,*area[2:]]
        if wrap or side:
            from .contour_flow import flow as wrap_lines
            book['contourPlan'] = wrap_lines(node,area,column,book['scenePlan'],assets,rows,recipe,book,draw,ink,accent)
        elif custom:
            copy_recipe = recipe.model_copy(update=dict(structure='stack',emphasis=None,focusPhrase=None)) if joint else recipe
            arrange(node,base,rows,copy_recipe,book,split,draw,fit_text,ink,accent,rule)
        elif mode=='matrix':
            keys = list(rows[0]['fields'])
            for j,line in enumerate(split(base,[1]*(len(keys)+1),False,8)):
                for i,box in enumerate(split(line,[1]*(len(rows)+1),True,12)):
                    if not i and not j:
                        continue
                    row = rows[i-1]
                    value = (keys[j-1] if not i else row['label'] if not j else row['fields'][keys[j-1]])
                    draw(node,value,'heading' if not j else 'body',box,
                         accent if not i or row['id']==recipe.emphasis else ink)
        else:
            across = mode=='columns'
            weights = [1.25 if r['id']==recipe.emphasis else 1 for r in rows]
            if not across:
                for i,r in enumerate(rows):
                    role = 'heading' if r['id']==recipe.emphasis else 'body'
                    weights[i] = fit_text(r['text'],role,base[2]-16)['height']+12
            for row,box in zip(rows,split(base,weights,across,18)):
                strong = row['id']==recipe.emphasis
                x,y,w,h = box
                E.SubElement(node,'rect',x=str(x),y=str(y+4),width=str(rule) if studio else '4',height=str(max(1,h-8)),fill=accent)
                draw(node,row['text'],'heading' if strong else 'body',[x+16,y,w-16,h],accent if strong else ink)

    if not early and getattr(recipe,'sceneAnchor',None):
        from .scene_layers import scene
        if not visuals:
            raise ValueError('场景需要独立视觉区域')
        book['scenePlan'] = scene(recipe,assets,visuals,group,needs,extension)
    elif visuals and not early:
        across = (visuals[2]>=visuals[3] if recipe.arrangement=='auto' else recipe.arrangement=='across')
        boxes = split(visuals,[p.weight for p in recipe.parts],across)
        for i,(part,box) in enumerate(zip(recipe.parts,boxes)):
            key = f'visual{i+1}'
            x,y,w,h = box
            if min(w,h)<40:
                raise ValueError('图框过小，请减少组件或增大 share')
            needs.append(f'{part.kind} {part.ref}')
            if part.kind=='image':
                if part.ref not in assets:
                    raise ValueError('只能使用已登记图片 '+part.ref)
                with Image.open(assets[part.ref]['path']) as im:
                    scale = min(w/im.width,h/im.height)
                    iw,ih = round(im.width*scale),round(im.height*scale)
                node = group(key,box,'图像 '+part.ref[:80],[],'primary' if image_lead else 'support')
                E.SubElement(node,'image',href='asset:'+part.ref,x=str((w-iw)//2),y=str((h-ih)//2),
                             width=str(iw),height=str(ih))
            else:
                if part.kind=='icon':
                    side=min(w,h)
                    x,y,w,h=x+(w-side)//2,y+(h-side)//2,side,side
                field = part.kind if part.kind in ('preset','icon') else 'dataRef'
                objects.append(NativeObject(id=key,kind=part.kind,box=dict(x=x,y=y,w=w,h=h),
                    fill=accent,chartType=part.chartType,**{field:part.ref}))
                flow.append(dict(role=part.kind,newIds=[key],box=box,priority='support'))
                E.SubElement(canvas,'g',{'data-workbench-object':key})
    reason = '参考案例 '+recipe.caseId+' · '+lesson
    if studio:
        reason += f' · {recipe.structure} / {recipe.style}'
    if language:
        reason += ' · '+language['name']
    if isinstance(recipe,ArtRecipe) and recipe.harmonize:
        reason += ' · 图层调色'
    if modular:
        reason += ' · 自由组合 '+str(book['composition']['tracks'])
    if joint:
        reason += ' · '+('数字与图表相邻' if recipe.pairWith=='chart' else '数字与场景相邻，说明紧邻图表')
    plan = dict(flow=flow,compositionReason=reason)
    relation = (bp.get('designChoice') or {}).get('relation')
    if not relation:
        from .reader_tasks import intent
        relation = intent(book,page,tools.ctx.metadata.get('layoutSelections',{}).get(sid,{}),None)['primary']
    images = [assets[p.ref] for p in recipe.parts if p.kind=='image']
    if getattr(recipe,'middleImage',None):
        images.append(assets[recipe.middleImage])
    images.extend(assets[k] for k in getattr(recipe,'imageLinks',{}).values())
    source = ('generated' if any(not image.get('registered') for image in images)
              else 'registered' if images else 'editable')
    return Alternative(svg=E.tostring(canvas,encoding='unicode'),nativeObjects=objects,
                       designExplanation=reason,visualBlueprint=reason,layoutPlan=plan,
                       assetPlan=dict(mainSource=source,purpose=reason),assetNeeds=needs,
                       designChoice=dict(relation=relation,layout='custom',reason=reason))


def adjust_recipe(book, recipe, fix, page):
    mode,share,_ = book['patterns'][recipe.caseId]
    if getattr(recipe,'language',None) in book.get('languages',{}):
        share = book['languages'][recipe.language]['share']
    share = recipe.share or share
    if getattr(recipe,'modular',False) and fix=='structure':
        return recipe.model_copy(update=dict(tracks=[],alternateLayout=not recipe.alternateLayout))
    if getattr(recipe,'evidenceRef',None) and fix=='structure':
        return recipe.model_copy(update={'pairWith':'scene' if recipe.pairWith=='chart' else 'chart'})
    if fix in ('wrap','straighten'):
        return recipe.model_copy(update={'wrapContour':fix=='wrap'})
    if fix in ('confine','extend','cleanEdges','soften'):
        if not getattr(recipe,'sceneAnchor',None):
            raise ValueError('请先选择有双图层的场景')
        change = {'confine':dict(freeScene=False),'extend':dict(freeScene=True),
                  'cleanEdges':dict(photoFinish='clean'),'soften':dict(photoFinish='soft')}
        if isinstance(recipe,DirectedRecipe) and fix in ('cleanEdges','soften'):
            change[fix]['lightFrom'] = None
            if isinstance(recipe,JointRecipe):
                change[fix]['contact'] = False
        return recipe.model_copy(update=change[fix])
    if isinstance(recipe,ArtRecipe) and fix=='harmonize':
        if not recipe.clusters or not recipe.language:
            raise ValueError('调色需要已选组合图层与案例风格')
        return recipe.model_copy(update={'harmonize':True})
    if isinstance(recipe,ArtRecipe) and fix=='simplify':
        return recipe.model_copy(update={'clusters':{},'badge':None,'plate':None,'harmonize':False})
    if getattr(recipe,'imageLinks',{}) and fix in ('structure','space'):
        raise ValueError('请用完整 concept 调整证据分组及图片归属')
    if isinstance(recipe,StudioRecipe) and (fix=='structure' or (fix=='space' and not recipe.parts)):
        updates = {'structure':'grid' if recipe.structure=='stack' else 'stack'}
        if isinstance(recipe,GuidedRecipe):
            updates['focusPhrase'] = None
        if getattr(recipe,'bands',None):
            updates.update(bands=[],order=[k for group in recipe.bands for k in group])
        return recipe.model_copy(update=updates)
    if fix=='structure':
        return recipe.model_copy(update={'caseId':'9' if mode=='columns' else '3'})
    if fix=='hierarchy':
        if getattr(recipe,'focusPhrase',None):
            raise ValueError('请用完整 concept 指定新的重点及对应原文')
        if not page.get('bullets'):
            raise ValueError('无正文时请指定新的构图')
        first = recipe.bands[0][0] if getattr(recipe,'bands',None) else (recipe.order or ['b1'])[0]
        return recipe.model_copy(update={'emphasis':first})
    if fix=='space' and (not recipe.parts or mode=='columns'):
        return recipe.model_copy(update={'caseId':'9','share':max(28,share-12)})
    if not recipe.parts:
        raise ValueError('当前无图像组件，请先指定新方案')
    return recipe.model_copy(update={'share':min(70,share+12) if fix=='visual' else max(28,share-12)})


def saved_flow(branch):
    return read_json(branch.folder/'design.json')['pages'][0]['blueprint']['layoutPlan']['flow']


def image_studies(blueprint,assets,book,schema):
    """Automatic gallery only: use the single registered picture actually selected in the brief."""
    import re
    if (blueprint.get('assetPlan') or {}).get('mainSource')!='registered':return []
    ids=set(re.findall(r'[A-Za-z][A-Za-z0-9_.-]*',' '.join(blueprint.get('assetNeeds',[]))))
    selected=[k for k,v in assets.items() if k in ids and v.get('registered')]
    if len(selected)!=1:return []
    ref=selected[0];asset=assets[ref]
    aspect=asset['width']/asset['height']
    # Same evidence, different reading paths: a full-height image beside the text axis
    # versus a full-width title followed by the evidence and its reading key.
    studies=[]
    for mode in ('feature','rows'):
        case=next((k for k,v in book['patterns'].items() if v[0]==mode),None)
        if not case:continue
        share=round((620 if mode=='feature' else 496)*aspect/11.5)
        studies.append(schema(caseId=case,structure='stack',parts=[Part(kind='image',ref=ref)],
                              share=max(38,min(64,share))))
    return studies


def compose(tools, value):
    from .codex_tools import stable_hash
    from .design_decision import guide
    page = tools.pages[0]
    sid = page['slideId']
    tools.blueprint(sid)
    design = read_json(tools.folder/'design.json')
    root = tools.folder/'gallery'
    root.mkdir(exist_ok=True)
    scope=tools.ctx.metadata.get('chapterScope') if tools.revision()>=82 else None
    assets = {a['assetId']:dict(a,registered=True) for a in assets_context(tools.ctx)
              if not scope or a['assetId'] in scope['assets']}
    for path in (tools.folder/'images').glob('*/asset.json'):
        asset = read_json(path)
        assets[asset['assetId']] = asset
    schema = ModularRecipe if isinstance(value,ModularCompose) else JointRecipe if isinstance(value,JointCompose) else DirectedRecipe if isinstance(value,DirectedCompose) else ContourRecipe if isinstance(value,ContourCompose) else FreeRecipe if isinstance(value,FreeCompose) else SceneRecipe if isinstance(value,SceneCompose) else IntegratedRecipe if isinstance(value,IntegratedCompose) else BandedRecipe if isinstance(value,BandedCompose) else GuidedRecipe if isinstance(value,GuidedCompose) else ArtRecipe if isinstance(value,ArtCompose) else StudioRecipe if isinstance(value,StudioCompose) else Recipe
    base = None
    remove = set(getattr(value,'removeClusters',[]))
    if value.reviseFrom:
        if not (value.issue or '').strip() or value.contrast or not (value.adjust or value.concept or remove):
            raise ValueError('请说明原图可见问题并传 adjust 或替换 concept，保留原图作对照')
        if not (root/'latest.json').is_file():
            raise ValueError('请先查看本轮样张')
        base = next((v for v in read_json(root/'latest.json') if v['proofId']==value.reviseFrom),None)
        if not base or not base.get('recipe') or sha256(root/value.reviseFrom/'page.png')!=base['sha256']:
            raise ValueError('只能调整最近一次案例构图样张')
        recipe = value.concept or schema.model_validate(base['recipe'])
        if remove:
            if not remove<=recipe.clusters.keys():
                raise ValueError('只能去除原方案中已绑定的组合图层')
            kept = {k:v for k,v in recipe.clusters.items() if k not in remove}
            recipe = recipe.model_copy(update={'clusters':kept,'harmonize':recipe.harmonize and bool(kept)})
        plans = [adjust_recipe(tools.knowledge,recipe,value.adjust,page) if value.adjust else recipe]
    else:
        if value.adjust or value.issue or remove:
            raise ValueError('调整必须引用原图 reviseFrom')
        selection = tools.ctx.metadata.get('layoutSelections',{}).get(sid,{})
        hint = guide(tools.knowledge,page,selection)
        refs = references(tools.knowledge,page,hint)
        main = value.concept or schema(caseId=refs[0]['caseId'])
        if issubclass(schema,StudioRecipe) and not value.concept and len(page.get('bullets',[]))>1:
            if hint['relation'] in ('timeline','process'):
                main.structure = 'timeline'
            art=(tools.ctx.metadata.get('artDirection') or {}).get('pages',{}).get(sid,{})
            if art.get('kind') in ('decision','editorial','close'):
                # Only privilege an item the author actually identified. A page number or
                # first bullet alone is never evidence of editorial importance.
                flow=(design['pages'][0]['blueprint'].get('layoutPlan') or {}).get('flow',[])
                leads=[k for row in flow if row.get('priority')=='primary' for k in row.get('contentIds',[])
                       if k in {f'b{i+1}' for i in range(len(page['bullets']))}]
                if len(leads)==1:
                    main=main.model_copy(update=dict(structure='asymmetric',emphasis=leads[0]))
        studies=[]
        if not value.concept and not value.contrast and schema is ModularRecipe and len(page.get('bullets',[]))>1:
            art=(tools.ctx.metadata.get('artDirection') or {}).get('pages',{}).get(sid,{})
            if art.get('kind')=='scene' and not selection.get('hybridBackground'):
                studies=image_studies(design['pages'][0]['blueprint'],assets,tools.knowledge,schema)
        plans = studies or [main]
        if studies:
            pass  # The pair is complete; do not add a text-only fallback that drops the photograph.
        elif value.contrast:
            plans.append(value.contrast)
        elif getattr(main,'modular',False):
            plans.append(main.model_copy(update=dict(tracks=[],alternateLayout=not main.alternateLayout)))
        elif getattr(main,'evidenceRef',None):
            plans.append(main.model_copy(update={'pairWith':'scene' if main.pairWith=='chart' else 'chart'}))
        elif getattr(main,'sceneSide',None):
            plans.append(main.model_copy(update={'wrapContour':not main.wrapContour}))
        elif getattr(main,'wrapContour',False):
            plans.append(main.model_copy(update={'wrapContour':False}))
        elif getattr(main,'middleImage',None) and not main.freeScene:
            plans.append(main.model_copy(update={'middleImage':None}))
        elif getattr(main,'freeScene',False):
            plans.append(main.model_copy(update={'freeScene':False}))
        elif isinstance(main,DirectedRecipe) and main.sceneAnchor:
            plans.append(main.model_copy(update=dict(sceneAnchor=None,photoFinish='clean',groundPct=8,lightFrom=None,**({'contact':False} if isinstance(main,JointRecipe) else {}))))
        elif getattr(main,'sceneAnchor',None):
            plans.append(main.model_copy(update={'sceneAnchor':None}))
        elif getattr(main,'imageLinks',{}):
            # Keep the same evidence and reading order while comparing local and shared framing.
            photos = [Part(kind='image',ref=main.imageLinks[k]) for group in main.bands
                      for k in group if k in main.imageLinks]
            if len(main.parts)+len(photos)<=6:
                plans.append(main.model_copy(update=dict(imageLinks={},parts=main.parts+photos)))
        elif issubclass(schema,StudioRecipe) and len(page.get('bullets',[]))>1:
            other = ('stack' if main.structure in ('asymmetric','orbit','grid') else
                     'asymmetric' if main.emphasis else 'grid')
            updates = {'structure':other}
            if isinstance(main,GuidedRecipe):
                updates['focusPhrase'] = None
            if getattr(main,'bands',None):
                updates.update(bands=[],order=[k for group in main.bands for k in group])
            plans.append(main.model_copy(update=updates))
        else:
            mode = tools.knowledge['patterns'][main.caseId][0]
            # With no images, the three text-and-scene patterns collapse to the same reading order.
            for ref in refs:
                if ref['layout']==mode:
                    continue
                if not main.parts and not {ref['layout'],mode}.intersection({'matrix','columns'}):
                    continue
                plans.append(main.model_copy(update={'caseId':ref['caseId']}))
                break

    views, signatures, failures = [], [], []
    # Compare bound input phrases separately from their Office line fragments.
    binding = stable_hash([design['pages'][0]['blueprint']['headline'],page.get('bullets',[])])
    for recipe in plans:
        try:
            resolved = None
            if isinstance(recipe,StudioRecipe):
                from .layout_system import style_for
                protected = (tools.ctx.metadata.get('layoutSelections',{}).get(sid,{}).get('hybridBackground')
                             or design['pages'][0]['blueprint'].get('backgroundRef'))
                resolved = style_for(tools.knowledge,recipe,design['palette'],protected)
            art = compile_page(tools,recipe,design,assets,resolved=resolved)
            with TemporaryDirectory(dir=root) as tmp:
                branch, feedback = alternate(tools,art,tmp,resolved[1] if resolved else None)
                contour = None
                if resolved and 'contourPlan' in resolved[0]:
                    contour = (resolved[0]['contourPlan'],resolved[0]['scenePlan'],assets)
                shot = snapshot(branch,root,contour)
                if base and shot['sha256']==base['sha256']:
                    raise ValueError('修改没有改变实际画面，请换结构、素材或强调对象')
                if any(v['sha256']==shot['sha256'] for v in views):
                    continue
                signatures.append(dict(shot))
                shot.pop('text')
                shot.pop('axes')
                frames = {r['newIds'][0]:r['box'] for r in saved_flow(branch)}
                shot.update(recipe=recipe.model_dump(),boundCopy=binding,frames=frames,
                            imageFit=feedback.get('imageFit',[]),
                            typography=feedback.get('typeFeedback',[]))
                if resolved and 'composition' in resolved[0]:
                    shot['composition'] = resolved[0]['composition']
                    from .modular_layout import inspect_composition
                    inspect_composition(shot,root/shot['proofId']/'page.png')
                if resolved and 'jointPlan' in resolved[0]:
                    shot['jointPlan'] = resolved[0]['jointPlan']
                if resolved and 'contourPlan' in resolved[0]:
                    shot['contourPlan'] = resolved[0]['contourPlan']
                if resolved and 'bandPlan' in resolved[0]:
                    shot['bandPlan'] = resolved[0]['bandPlan']
                if resolved and resolved[0].get('imagePairs'):
                    shot['imagePairs'] = resolved[0]['imagePairs']
                if issubclass(schema,SceneRecipe):
                    from .scene_layers import balance
                    shot['balance'] = balance(root/shot['proofId']/'page.png')
                    if 'scenePlan' in resolved[0]:
                        shot['scenePlan'] = resolved[0]['scenePlan']
                    if issubclass(schema,DirectedRecipe) and 'scenePlan' in shot:
                        from .scene_direction import observe
                        observe(shot,root/shot['proofId']/'page.png',assets)
                views.append(shot)
        except ValueError as exc:
            failures.append(dict(caseId=recipe.caseId,error=str(exc)[:450]))
    if not views:
        raise ValueError('未生成有效新图，保留上次样张 '+str(failures))
    if base:
        original = read_json(root/value.reviseFrom/'source.json')
        signatures.append(original['item'])
        views.append(base)
        views[0]['revision'] = dict(parent=value.reviseFrom,issue=value.issue,
            action=value.adjust or 'replace',beforeOverflow=base['overflow'],afterOverflow=views[0]['overflow'],
            beforePt=base['minPt'],afterPt=views[0]['minPt'])
        if remove:
            views[0]['revision']['removed'] = sorted(remove)
    comparison = (relationship(*signatures) if len(signatures)==2 else '单张有效样张')
    if len(views)==2 and views[0]['boundCopy']==views[1].get('boundCopy'):
        if signatures[0]['text']!=signatures[1]['text']:
            comparison='绑定文案相同，实图断行、分组或图表文字不同，核对显示完整性'
        if base:
            views[0]['revision']['newOverflow'] = sorted(set(views[0]['overflow'])-set(base['overflow']))
    # Promote only a successfully rendered editable draft; the verdict may select either one.
    saved = read_json(root/views[0]['proofId']/'source.json')
    if stable_hash([saved[k] for k in ('design','authored','item')])[:16]!=views[0]['proofId']:
        raise ValueError('候选源校验失败')
    tools.design(tools.calls['ppt_save_design'][0].model_validate(saved['design']))
    payload = {k:v for k,v in saved['authored'].items() if k not in ('assetRefs','dependencyHash')}
    tools.write_page(tools.calls['ppt_write_page'][0].model_validate(payload),preview=False)
    if sha256(tools.folder/'svg_output/001.svg')!=views[0]['svgHash']:
        raise ValueError('预览期间素材或可编辑源有变化，请重新试排')
    if issubclass(schema,GuidedRecipe):
        from .art_direction import review
        review(tools.knowledge,views,page)
        if issubclass(schema,SceneRecipe):
            from .scene_layers import assess
            assess(views)
            if issubclass(schema,FreeRecipe):
                from .scene_finish import review as scene_review
                scene_review(views)
                if issubclass(schema,ContourRecipe):
                    from .contour_flow import critique
                    critique(views)
                    if issubclass(schema,DirectedRecipe):
                        from .scene_direction import compare
                        compare(views)
                        if schema is ModularRecipe:
                            from .modular_layout import review_composition
                            review_composition(views)
    write_json(root/'latest.json',views)
    result = dict(status='page_ready',slideId=sid,comparison=comparison,views=views,failures=failures)
    if tools.revision() in range(64,PRESENTATION_REVISION+1):
        from .page_gallery import shared_issues
        result['sharedIssues']=shared_issues(views)
    if issubclass(schema,ArtRecipe):
        from .visual_comparison import critique
        result['review'] = critique(views,tools.knowledge)
    return result
