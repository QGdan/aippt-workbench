"""Fill existing PPTX objects; the original package remains the design authority."""
import base64,json,zipfile
from io import BytesIO
from copy import deepcopy
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path
from lxml import etree as E
from pydantic import Field
from ..contracts import Model,load_project
from ..runtime import read_json,write_json,write_bytes,sha256

NS={'p':'http://schemas.openxmlformats.org/presentationml/2006/main',
    'a':'http://schemas.openxmlformats.org/drawingml/2006/main',
    'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}


class TextFill(Model):
    shapeId:int
    text:str=Field(max_length=1200)


class NativePage(Model):
    sourceSlide:int=Field(ge=1)
    explanation:str
    texts:list[TextFill]


class NativeReview(Model):
    summary:str
    issues:list[str]=Field(default_factory=list)
    texts:list[TextFill]=Field(default_factory=list)


def slide_catalog(data):
    from pptx import Presentation
    from ..office_bridge import walk_native_shapes
    deck=Presentation(BytesIO(data));pages=[]
    for index,slide in enumerate(deck.slides,1):
        rows=[]
        for shape,path,transform,bounds in walk_native_shapes(slide.shapes):
            if bounds is None or not shape.has_text_frame or not shape.text.strip():continue
            frame=shape.text_frame; runs=[r for p in frame.paragraphs for r in p.runs]
            fonts=[dict(name=r.font.name,sizePt=r.font.size.pt if r.font.size else None) for r in runs]
            box=[round(v,2) for v in bounds]
            rows.append(dict(shapeId=shape.shape_id,groupPath=list(path[:-1]),text=shape.text,box=box,
                boxPt=dict(zip(('x','y','w','h'),box)),groupScale=[transform[0],transform[1]],fontRuns=fonts,
                marginsPt=dict(left=frame.margin_left.pt,right=frame.margin_right.pt,top=frame.margin_top.pt,bottom=frame.margin_bottom.pt),
                wordWrap=frame.word_wrap))
        pages.append(dict(sourceSlide=index,texts=rows,units='pt',canvasPt=[deck.slide_width.pt,deck.slide_height.pt],canvasReference=[1280,720]))
    return pages


def fill_slide(xml,fills,*,complete=True,fit=None):
    """Fill existing objects. Adjust changed text frames only with explicit runtime rules."""
    root=E.fromstring(xml);known={}
    for shape in root.findall('.//p:sp',NS):
        ident=shape.find('p:nvSpPr/p:cNvPr',NS);body=shape.find('p:txBody',NS)
        if ident is not None and body is not None and ''.join(body.itertext()).strip():known[int(ident.get('id'))]=body
    values={f['shapeId']:f['text'] for f in fills}
    if len(values)!=len(fills) or not set(values)<=set(known):raise ValueError('原模板文字对象ID不匹配')
    if complete and set(values)!=set(known):raise ValueError('必须逐一处理原模板文字，不能遗留样例标题或数字')
    changed=set()
    for ident,text in values.items():
        body=known[ident];paragraphs=body.findall('a:p',NS)
        original_text='\n'.join(paragraph_text(p) for p in paragraphs)
        if text==original_text:continue
        changed.add(ident)
        # Preserve unchanged paragraphs and runs, including rich-text emphasis.
        for index,line in enumerate(text.split('\n')):
            if index<len(paragraphs):p=paragraphs[index]
            else:
                p=deepcopy(paragraphs[-1]) if paragraphs else E.Element('{'+NS['a']+'}p')
                body.append(p)
            replace_paragraph(p,line)
        for p in paragraphs[len(text.split('\n')):]:body.remove(p)
    if not changed:return xml
    if fit:
        from .native_text_fit import apply
        apply(root,fit,{i for i in changed if values[i]})
    return E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)


def paragraph_text(paragraph):
    return ''.join('\v' if n.tag=='{'+NS['a']+'}br' else ''.join(n.xpath('./a:t/text()',namespaces=NS))
                   for n in paragraph if n.tag in ('{'+NS['a']+'}r','{'+NS['a']+'}fld','{'+NS['a']+'}br'))


def replace_paragraph(paragraph,text):
    runs=paragraph.findall('a:r',NS)
    old=''.join(r.findtext('a:t','',NS) for r in runs)
    if old==text:return
    if paragraph.find('a:fld',NS) is not None or paragraph.find('a:br',NS) is not None:
        raise ValueError('该文字含字段或软换行，需明确槽位后局部替换，已保留原稿')
    if not runs:
        run=E.Element('{'+NS['a']+'}r');E.SubElement(run,'{'+NS['a']+'}t')
        end=paragraph.find('a:endParaRPr',NS)
        paragraph.insert(list(paragraph).index(end) if end is not None else len(paragraph),run)
        runs=[run]
    owners=[i for i,r in enumerate(runs) for _ in r.findtext('a:t','',NS)]
    output=['']*len(runs)
    for tag,i,j,a,b in SequenceMatcher(None,old,text,autojunk=False).get_opcodes():
        if tag=='equal':
            for position,char in zip(range(i,j),text[a:b]):output[owners[position]]+=char
        elif tag in ('insert','replace'):
            owner=owners[i] if tag=='replace' and i<len(owners) else owners[i-1] if i else 0
            output[owner]+=text[a:b]
    for run,value in zip(runs,output):
        leaf=run.find('a:t',NS)
        if leaf is None:leaf=E.SubElement(run,'{'+NS['a']+'}t')
        leaf.text=value


def compose_pptx(data,pages):
    """Select original slide parts, without rebuilding or flattening their design."""
    out=BytesIO()
    with zipfile.ZipFile(BytesIO(data)) as source:
        presentation=E.fromstring(source.read('ppt/presentation.xml'))
        rels=E.fromstring(source.read('ppt/_rels/presentation.xml.rels'))
        targets={r.get('Id'):r.get('Target') for r in rels}
        listing=presentation.find('p:sldIdLst',NS);slides=list(listing)
        numbers=[p['sourceSlide'] for p in pages]
        if len(set(numbers))!=len(numbers) or any(n<1 or n>len(slides) for n in numbers):raise ValueError('请选择互不重复的实际原模板页面')
        for element in list(listing):listing.remove(element)
        edits={}
        for page in pages:
            element=slides[page['sourceSlide']-1];listing.append(element)
            import posixpath
            part=posixpath.normpath(posixpath.join('ppt',targets[element.get('{'+NS['r']+'}id')]))
            edits[part]=fill_slide(source.read(part),page['texts'])
        if numbers==list(range(1,len(slides)+1)) and all(source.read(p)==v for p,v in edits.items()):return data
        if numbers!=list(range(1,len(slides)+1)):
            edits['ppt/presentation.xml']=E.tostring(presentation,xml_declaration=True,encoding='utf-8',standalone=True)
        # Unselected parts remain intact, but are no longer presented. This preserves
        # relationships/media without reconstructing Office-specific extension data.
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as target:
            for item in source.infolist():target.writestr(item,edits.get(item.filename,source.read(item.filename)))
    return out.getvalue()


def create(ctx,pack,outline,folder):
    from .upstream_studio import invoke
    from ..planning.pages import page_materials,page_source_context
    from ..office_bridge import import_pptx
    from .polish import rendered_pages,visual_round
    folder.mkdir(parents=True,exist_ok=True)
    result_file=folder/'quality/result.json'
    if result_file.exists():
        saved=read_json(result_file)
        if saved['projectToken']==sha256(ctx.root/'project.json'):return saved
    source=base64.b64decode(pack['nativePptxData']);catalog=slide_catalog(source)
    pages=outline['pages'];selected=[]
    def progress(stage,message):ctx.bench.store.update(ctx.root,ctx.job['id'],'stage.'+stage,stage=message,progress=dict(stageId=stage,status='running'))
    for index,page in enumerate(pages,1):
        progress('production',f'原版模板内容适配 {index}/{len(pages)}')
        directory=folder/'pages'/page['slideId']
        def author(page=page,directory=directory):
            available=[p for p in catalog if p['sourceSlide'] not in {v['sourceSlide'] for v in selected}]
            context=dict(goal=ctx.request.goal,outline=outline,page=page,index=index,total=len(pages),materials=page_materials(ctx.spec,page),availableSlides=available)
            value=NativePage.model_validate(invoke(ctx,
                'Fill an ORIGINAL PowerPoint template without changing its design. Return JSON. Select one available sourceSlide appropriate for this page, using the attached actual original overview. First/last pages should use original cover/closing designs. Reuse actual native text objects ONLY. Supply texts for EVERY nonempty text shape on the chosen slide, identified by shapeId; clear irrelevant decorative/sample English with empty text. No old sample facts/numbers. Fit concise wording to original character count, box and typography; never shrink original titles into prose. Keep essential qualifications visible; source detail may be explained in explanation, but do not claim to have written speaker notes. Preserve exact task facts, clearly distinguish proposals. Do not invent budgets or percentages. Do not choose a data chart page with unsupported sample data. DO NOT add opaque panels, cards, title bands or footer bars: the original design is authoritative. No new shapes or geometric edits.',
                context,NativePage.model_json_schema(),directory,
                images=[pack['overviewData']]))
            raw=value.model_dump(mode='json')
            if raw['sourceSlide'] not in {v['sourceSlide'] for v in available}:raise ValueError('模型选择了不可用的原模板页面')
            return raw
        value=ctx.step('native-template-page-'+page['slideId'],f'填充原版模板第{index}页',author)
        selected.append(value)
    write_bytes(folder/'deck.pptx',compose_pptx(source,selected))
    exported=None;reviews={};rounds=[];changes=[]
    for number in ((1,2) if ctx.metadata.get('automaticModelRepairs',True) else (1,)):
        round_folder=folder/f'round-{number:02d}';round_folder.mkdir(exist_ok=True)
        ctx.step('native-template-publish-'+str(number),'保存原版模板页面及对象映射',
            lambda:import_pptx(ctx.root,folder/'deck.pptx','原版模板内容适配.pptx',page_identity=pages),mutates=True)
        local=replace(ctx,name=ctx.name+':native-template-'+str(number),folder=round_folder,spec=load_project(ctx.root).model_dump(mode='json'),metadata={**ctx.metadata,'_polishing':True})
        progress('refinement','查看原版模板的实际PowerPoint页图')
        exported=rendered_pages(local);rounds.append(visual_round(exported,pages,number));changed=False
        for index,page in enumerate(pages,1):
            image=Path(exported['images'])/f'slide-{index:03d}.png';directory=round_folder/page['slideId']
            def review(index=index,page=page,image=image,directory=directory):
                return NativeReview.model_validate(invoke(ctx,
                    'Review the attached actual PowerPoint page filled in its original template. Return JSON. Detect real clipping, text crowding, inappropriate leftover sample text, wrong facts or opaque overlays. Preserve original geometry, images, typography, gradients and visual identity. NEVER add colored panels/cards/bars or redesign it. You may propose texts replacements for existing shapeIds only, to shorten or clarify wording while preserving task facts. On verificationOnly return texts=[] and report remaining actual issues. Do not invent facts. A valid sparse template needs no edits.',
                    dict(page=page,currentFill=selected[index-1],sourceContext=page_source_context(ctx.spec,page),verificationOnly=number==2),NativeReview.model_json_schema(),directory,
                    images=['data:image/png;base64,'+base64.b64encode(image.read_bytes()).decode()])).model_dump(mode='json')
            result=ctx.step(f'native-template-review-{number}-'+page['slideId'],'检查原版模板实际页图',review)
            reviews[page['slideId']]=result
            if number==1 and result['texts'] and ctx.metadata.get('automaticModelRepairs',True):
                updates={v['shapeId']:v['text'] for v in result['texts']};known={v['shapeId'] for v in selected[index-1]['texts']}
                if not set(updates)<=known:raise ValueError('精修只能修改现有文字对象')
                for value in selected[index-1]['texts']:
                    if value['shapeId'] in updates:value['text']=updates[value['shapeId']]
                changes.append(dict(slideId=page['slideId'],round=number,operations=len(updates),kind='original-text-fill'))
                changed=True
        if not changed:break
        write_bytes(folder/'deck.pptx',compose_pptx(source,selected))
    token=sha256(ctx.root/'project.json');quality=folder/'quality';quality.mkdir(exist_ok=True)
    remaining=[dict(slideId=ident,severity='warning',problem=issue,fix='保留原版设计，继续针对文字表达修正') for ident,value in reviews.items() for issue in value['issues']]
    repaired=len({c['slideId'] for c in changes})
    report=dict(status='needs_attention' if remaining else 'polished',projectToken=token,buildId=exported['buildId'],renderer=exported['renderer'],reviews=reviews,remainingIssues=remaining,suggestions=[],visualRounds=rounds,reviewedPages=len(reviews),repairedPages=repaired,changes=changes,methods=[],templatePackage={k:pack[k] for k in ('id','revision','title','resourceHash')},engine='Original PPTX text-object fill; original package preserved',templateWorkspace=True,wholeDeckImages=False)
    write_json(quality/'polish-report.json',report)
    result=dict(status='generated',buildId=exported['buildId'],projectToken=token,officeReport=exported.get('officeReport'),polishReport=str((quality/'polish-report.json').relative_to(ctx.root)),polishStatus=report['status'],remainingIssues=len(remaining),reviewedPages=len(reviews),repairedPages=repaired,nextActionHint='原版PPTX图形与背景保持；仅修改原有文字。不可重新设计或叠加纯色遮盖。')
    result['quality']=exported['quality']
    write_json(result_file,result);write_json(folder/'filled-pages.json',selected)
    write_json(ctx.root/'upstream-authoring/current.json',dict(projectToken=token,nativeTemplate=True,
        result=str(result_file.relative_to(ctx.root)),templatePack={k:pack[k] for k in ('id','revision','title','resourceHash')}))
    progress('delivery','原版模板内容适配和实际页图检查已完成')
    return result
