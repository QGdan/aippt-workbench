"""Import editable objects while retaining the original PPTX as the export authority."""
from copy import deepcopy
from hashlib import sha256 as hash_bytes
from io import BytesIO
from pathlib import Path
import os,re,shutil,zipfile
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from .runtime import read_json,write_json,write_bytes,sha256
from .contracts import Project,contained
from .agent.mutation import project_lock,commit_project
from .agent.table_lineage import verified_tables,source_still_current


def rgb(color,fallback):
    try:return str(color.rgb) if color.rgb else fallback
    except (ValueError,AttributeError,TypeError):return fallback


def walk_native_shapes(shapes, path=(), transform=(1,1,0,0)):
    """Yield original shape identity and slide-space bounds through nested groups."""
    sx,sy,ox,oy=transform
    for shape in shapes:
        current=(*path,shape.shape_id)
        if shape.shape_type==6:
            xfrm=shape._element.grpSpPr.xfrm
            if xfrm is None or xfrm.chExt is None:
                yield shape,current,transform,None
                continue
            gx=xfrm.ext.cx/max(1,xfrm.chExt.cx);gy=xfrm.ext.cy/max(1,xfrm.chExt.cy)
            nested=(sx*gx,sy*gy,ox+sx*(xfrm.off.x-gx*xfrm.chOff.x)/12700,oy+sy*(xfrm.off.y-gy*xfrm.chOff.y)/12700)
            yield from walk_native_shapes(shape.shapes,current,nested)
        else:
            yield shape,current,transform,(ox+shape.left.pt*sx,oy+shape.top.pt*sy,shape.width.pt*sx,shape.height.pt*sy)



def _verified_frame_sources(file, presentation, identities, promises, datasets):
    """Resolve every promised original frame and verify its complete CSV values before import."""
    if not promises: return {}
    from .audit import chart_data
    by_id = {d['datasetId']: d for d in datasets}
    ids = [p['slideId'] for p in identities or ()]
    checked = {}
    with zipfile.ZipFile(file) as archive:
        for sid, promise in promises.items():
            try:
                frame_id, ref = promise['shapeId'], promise['dataRef']
                if ids.count(sid) != 1 or type(frame_id) is not int or frame_id <= 0 or ref not in by_id:
                    raise ValueError('冻结页、图框或来源数据集不存在或不唯一')
                slide = presentation.slides[ids.index(sid)]
                tree = slide._element.xpath('p:cSld/p:spTree')[0]
                if sum(n.get('id') == str(frame_id) for n in tree.xpath('.//p:cNvPr')) != 1:
                    raise ValueError('原生图框标识不存在或不唯一')
                target = next((s for s in slide.shapes if s.shape_id == frame_id and s.has_chart), None)
                if target is None: raise ValueError('冻结图框不是顶层原生图表')
                plots = target.chart.plots
                if len(plots) != 1: raise ValueError('冻结图框不是单图类型')
                chart_ns = '{http://schemas.openxmlformats.org/drawingml/2006/chart}'
                plot = plots[0]._element
                direction = plot.find(chart_ns + 'barDir')
                kind = 'line' if plot.tag == chart_ns+'lineChart' else (
                    {'bar':'bar','col':'column'}.get(direction.get('val'))
                    if plot.tag == chart_ns+'barChart' and direction is not None else None)
                if not kind or kind != promise['chartType']: raise ValueError('冻结图框类型不符')
                chart_data(archive, str(target.chart.part.partname).lstrip('/'), by_id[ref])
                checked[sid] = (frame_id, ref)
            except (KeyError, IndexError, ValueError, TypeError, AttributeError, zipfile.BadZipFile) as exc:
                raise ValueError(f'CHART_SOURCE_BINDING: {sid} 原生图框未能对应已冻结的来源数据：{exc}') from exc
    return checked


def import_pptx(root,file,filename,*,page_identity=None,dataset_bindings=None,desktop_baseline=None,frozen_chart_bindings=None,frozen_table_bindings=None,staged_datasets=None):
    root=Path(root);file=Path(file)
    with project_lock(root):
        before=read_json(root/'project.json');candidate=deepcopy(before)
        if staged_datasets:
            from .agent.chapter_data import merge_data
            candidate['datasets']=merge_data(candidate['datasets'],staged_datasets)
        presentation=Presentation(file);width=presentation.slide_width.pt;height=presentation.slide_height.pt
        if not presentation.slides:raise ValueError('PPTX 至少需要一页')
        if page_identity is not None and len(page_identity)!=len(presentation.slides):raise ValueError('原生PPT页数与大纲不一致')
        verified_frames=_verified_frame_sources(file,presentation,page_identity,frozen_chart_bindings,candidate['datasets'])
        verified_table=verified_tables(root,candidate,presentation,page_identity,frozen_table_bindings)
        from uuid import uuid4
        folder=root/'office-imports'/(sha256(file)[:16]+'_'+uuid4().hex[:8]);folder.mkdir(parents=True,exist_ok=True)
        original=folder/'original.pptx'
        if not original.exists():write_bytes(original,file.read_bytes())
        source_id='office_source_'+uuid4().hex[:12]
        candidate['sources'].append(dict(sourceId=source_id,path=original.relative_to(root).as_posix(),origin='PowerPoint/WPS修改稿：'+filename,sha256=sha256(original)))
        candidate.pop('officeSource',None);candidate['deck'].update(canvas=dict(widthPt=width,heightPt=height),slides=[],revision=before['deck']['revision']+1)
        stable_ids={}
        if desktop_baseline:
            from .compiler import find_build
            receipt=read_json(root/'desktop-edit'/desktop_baseline/'baseline.json')
            build=find_build(root,desktop_baseline)
            if receipt['buildId']!=desktop_baseline or receipt['buildSha256']!=sha256(build/'deck.pptx'):raise ValueError('桌面副本基线已失效')
            stable_ids={int(k):v for k,v in receipt['slideIds'].items()}
        used_slide_ids=set();mapping={};preserved=0
        for index,native in enumerate(presentation.slides):
            identity=page_identity[index] if page_identity else None
            known_id=stable_ids.get(native.slide_id)
            slide_id=identity['slideId'] if identity else known_id or 'office_'+str(native.slide_id)
            if not identity and not known_id and slide_id in stable_ids.values():
                from uuid import uuid4
                slide_id='office_'+uuid4().hex[:12]
            if slide_id in used_slide_ids:
                from uuid import uuid4
                slide_id='office_'+uuid4().hex[:12]
            used_slide_ids.add(slide_id);elements=[];bindings={};used=set();first_text=True
            frame=verified_frames.get(slide_id); imported_frame=False
            table=verified_table.get(slide_id); imported_table=False
            for shape,current,transform,bounds in walk_native_shapes(native.shapes):
                if bounds is None:preserved+=1;continue
                x,y,w,h=bounds
                if x<0 or y<0 or x+w>width+.01 or y+h>height+.01 or min(w,h)<=0:
                    preserved+=1;continue
                ident=shape.name if re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]*',shape.name) and shape.name not in used else 'object_'+'_'.join(map(str,current))
                element=dict(id=ident,boxPt=dict(x=x,y=y,w=w,h=h))
                if shape.has_text_frame and shape.text.strip():
                    native_title=shape.name.lower() in ('headline','title') or (shape.is_placeholder and int(shape.placeholder_format.type) in (1,3))
                    if first_text and 'headline' not in used and ((identity and shape.text.replace('\n','').strip()==identity['title'].replace('\n','').strip()) or (not identity and native_title)):ident='headline';element['id']=ident;first_text=False
                    paragraph=shape.text_frame.paragraphs[0];runs=list(paragraph.runs);font=runs[0].font if runs else paragraph.font
                    style_id='office_'+str(index)+'_'+'_'.join(map(str,current))
                    size=font.size or paragraph.font.size
                    candidate['theme']['textStyles'][style_id]=dict(fontSize=size.pt if size else 22,fontFamily=font.name or paragraph.font.name or candidate['theme']['fontFamily'],color=rgb(font.color,rgb(paragraph.font.color,'18212B')),bold=bool(font.bold if font.bold is not None else paragraph.font.bold),italic=bool(font.italic if font.italic is not None else paragraph.font.italic),underline=bool(font.underline),align={1:'left',2:'center',3:'right'}.get(paragraph.alignment,'left'))
                    element.update(type='text',text=shape.text,style=style_id)
                elif shape.has_table:
                    rows=[[cell.text for cell in row.cells] for row in shape.table.rows]
                    if len(rows)<2:preserved+=1;continue
                    element.update(type='table',rows=rows,fontSize=17)
                elif shape.has_chart:
                    try:
                        chart=shape.chart;data_id=slide_id+'_'+ident
                        data=dict(datasetId=data_id,categories=[str(c.label) for c in chart.plots[0].categories],series=[dict(name=s.name,values=[float(v) for v in s.values]) for s in chart.series],unit='',synthetic=False,sourceRefs=[dict(sourceId=source_id,pageIndex=index)])
                        from .contracts import Dataset
                        bound = frame is not None and current==(frame[0],)
                        binding = frame[1] if bound else (None if frame else (dataset_bindings or {}).get(slide_id,{}).get(shape.name))
                        original_dataset=next((d for d in candidate['datasets'] if d['datasetId']==binding),None)
                        if original_dataset and original_dataset['categories']==data['categories'] and original_dataset['series']==data['series']:
                            data_id=binding
                            if bound: imported_frame=True
                        elif bound:
                            raise ValueError('CHART_SOURCE_BINDING: 冻结图框的来源分类、系列或数值不一致')
                        else:
                            data=Dataset.model_validate(data).model_dump(mode='json');candidate['datasets']=[d for d in candidate['datasets'] if d['datasetId']!=data_id]+[data]
                        element.update(type='chart',chartType='line' if chart.chart_type in (4,63,64,65,66,67) else 'bar',dataRef=data_id)
                    except (ValueError,AttributeError,TypeError) as exc:
                        if frame is not None and current==(frame[0],):
                            raise ValueError(f'CHART_SOURCE_BINDING: {slide_id} 无法导入已核验的数据图框') from exc
                        preserved+=1;continue
                elif shape._element.tag.rsplit('}',1)[-1]=='pic':
                    try:image=shape.image
                    except (ValueError,AttributeError):preserved+=1;continue
                    if image.ext.lower() not in ('png','jpg','jpeg','webp'):preserved+=1;continue
                    digest=hash_bytes(image.blob).hexdigest();asset_id='office_image_'+digest[:16]
                    asset_file=folder/('image_'+digest[:16]+'.'+image.ext);write_bytes(asset_file,image.blob)
                    if not any(a['assetId']==asset_id for a in candidate['assetManifest']['assets']):candidate['assetManifest']['assets'].append(dict(assetId=asset_id,kind='image',path=asset_file.relative_to(root).as_posix(),sha256=sha256(asset_file),provenance='用户导入PPTX中的原始图片'))
                    element.update(type='image',assetRef=asset_id,fit='contain')
                else:preserved+=1;continue
                used.add(ident);elements.append(element);bindings[ident]=dict(path=list(current),transform=list(transform),name=shape.name)
                if table and current==(table['frameId'],) and element['type']=='table':
                    bindings[ident]['tableSource']=table; imported_table=True
            if not identity and 'headline' not in used:
                # Export paint order can put the source footer first; prefer an upper-page display title.
                upper = [e for e in elements if e['type']=='text' and e['boxPt']['y'] < height*.35]
                # An authored page-title is a heading even though page numbers are excluded.
                titles = [e for e in upper if re.fullmatch(r'page[-_.]?title', e['id'], re.I)]
                if not titles:
                    titles = [e for e in upper if not re.search(r'footer|source|label|page|caption|note',e['id'],re.I)]
                if titles:
                    headline=max(titles,key=lambda e:(candidate['theme']['textStyles'][e['style']]['fontSize'],-e['boxPt']['y']))
                    old_id=headline['id'];headline['id']='headline';bindings['headline']=bindings.pop(old_id);used.add('headline')
            if table and not imported_table:
                raise ValueError(f'TABLE_SOURCE_BINDING: {slide_id} 冻结来源表未被实际导入')
            if frame is not None and not imported_frame:
                raise ValueError(f'CHART_SOURCE_BINDING: {slide_id} 已冻结的数据图框未被实际导入')
            title=identity['title'] if identity else next((e['text'] for e in elements if e['id']=='headline'),'幻灯片 '+str(index+1))
            notes=identity.get('notes','') if identity else native.notes_slide.notes_text_frame.text if native.has_notes_slide else ''
            try:background=rgb(native.background.fill.fore_color,'paper')
            except (AttributeError,TypeError):background='paper'
            page=dict(slideId=slide_id,role='office',headline=title,background=background,notes=notes,claimIds=[],elements=elements)
            candidate['deck']['slides'].append(page);mapping[slide_id]=dict(nativeId=native.slide_id,bindings=bindings)
        candidate=Project.model_validate(candidate).model_dump(mode='json')
        snapshot=folder/'snapshot.json';write_json(snapshot,dict(deck=candidate['deck'],theme=candidate['theme'],datasets=candidate['datasets'],mapping=mapping))
        candidate['officeSource']=dict(path=original.relative_to(root).as_posix(),sha256=sha256(original),snapshot=snapshot.relative_to(root).as_posix(),snapshotSha256=sha256(snapshot),filename=filename,preservedObjects=preserved)
        candidate=Project.model_validate(candidate).model_dump(mode='json')
        result=dict(status='revised',published=True,revision=candidate['deck']['revision'],affectedSlides=[p['slideId'] for p in candidate['deck']['slides']],selectedSlideId=candidate['deck']['slides'][0]['slideId'],officeImported=True,filename=filename,preservedObjects=preserved)
        commit_project(root,sha256(root/'project.json'),candidate,result=result,update_manifest=True)
        return result


def find_shape(slide,path):
    shapes=slide.shapes
    for index,ident in enumerate(path):
        shape=next((s for s in shapes if s.shape_id==ident),None)
        if shape is None:raise ValueError('Office 对象映射丢失，请重新导入修改稿')
        if index<len(path)-1:shapes=shape.shapes
    return shape


def replace_text(frame,text):
    # Edits spanning differently formatted runs cannot be assigned reliably.
    # Keep unchanged runs (including hyperlink XML) intact and reject ambiguity.
    from difflib import SequenceMatcher
    lines=text.split('\n')
    original=list(frame.paragraphs)
    if len(original)!=len(lines) and any(len(p.runs)>1 for p in original):
        raise ValueError('混排文字段落数量改变，无法可靠保留样式；请在 PowerPoint 中编辑后重新导入')
    updates=[]
    for paragraph,line in zip(original,lines):
        runs=list(paragraph.runs)
        if len(runs)<=1:updates.append(None);continue
        old=''.join(run.text for run in runs);ranges=[];pos=0
        for run in runs:ranges.append((pos,pos+len(run.text)));pos+=len(run.text)
        edits=[]
        for tag,a,b,c,d in SequenceMatcher(None,old,line,autojunk=False).get_opcodes():
            if tag=='equal':continue
            candidates=[i for i,(start,end) in enumerate(ranges) if start<=a and b<=end and (a<b or start<a<end)]
            if not candidates and a==b and a==0:candidates=[0]
            if not candidates and a==b and a==len(old):candidates=[len(runs)-1]
            if len(candidates)!=1:raise ValueError('修改跨越混排文字样式边界，无法可靠保留样式；请在 PowerPoint 中编辑后重新导入')
            i=candidates[0];start=ranges[i][0];edits.append((i,a-start,b-start,line[c:d]))
        values=[run.text for run in runs]
        for i,a,b,replacement in reversed(edits):values[i]=values[i][:a]+replacement+values[i][b:]
        updates.append(values)
    while len(frame.paragraphs)<len(lines):
        template=deepcopy(frame.paragraphs[0]._p);frame._txBody.append(template)
    for index,paragraph in enumerate(list(frame.paragraphs)):
        if index>=len(lines):frame._txBody.remove(paragraph._p);continue
        runs=list(paragraph.runs)
        if index<len(updates) and updates[index] is not None:
            for run,value in zip(runs,updates[index]):run.text=value
            continue
        if runs:
            runs[0].text=lines[index]
            for run in runs[1:]:run.text=''
        else:paragraph.add_run().text=lines[index]


def build_office(root,spec,destination,resources):
    """Patch mapped objects into the original; retain untouched ZIP parts byte for byte."""
    from pptx.chart.data import CategoryChartData
    root=Path(root);source=spec['officeSource'];base=contained(root,source['path']);snapshot=read_json(contained(root,source['snapshot']))
    frozen=destination/'resources/office';frozen.mkdir(parents=True,exist_ok=True)
    for name,file in [('original.pptx',base),('snapshot.json',contained(root,source['snapshot']))]:
        shutil.copyfile(file,frozen/name);resources.append(dict(kind='office',id=name,path=(frozen/name).relative_to(destination).as_posix(),sha256=sha256(frozen/name)))
    from lxml import etree as E
    from .compiler import relationships,NS
    with zipfile.ZipFile(base) as archive:
        presentation=E.fromstring(archive.read('ppt/presentation.xml'))
        rels=relationships(archive,'ppt/presentation.xml')
        original_parts={int(item.get('id')):rels[item.get('{'+NS['r']+'}id')] for item in presentation.findall('p:sldIdLst/p:sldId',NS)}
    deck=Presentation(base);native={p.slide_id:p for p in deck.slides};baseline={p['slideId']:p for p in snapshot['deck']['slides']};mapping={};touched=set();touched_slides=set();changed=False;data_changed=False
    current_ids=[snapshot['mapping'][p['slideId']]['nativeId'] for p in spec['deck']['slides'] if p['slideId'] in snapshot['mapping']]
    original_ids=[p.slide_id for p in deck.slides]
    if current_ids!=original_ids:
        raise ValueError('导入稿的页面增删与排序请在PowerPoint/WPS中完成，再导入修改稿')
    for page in spec['deck']['slides']:
        old_page=baseline[page['slideId']];record=snapshot['mapping'][page['slideId']];slide=native[record['nativeId']];current={e['id']:e for e in page['elements']};old={e['id']:e for e in old_page['elements']};entries={}
        for ident,old_object in old.items():
            binding=record['bindings'][ident];shape=find_shape(slide,binding['path']);element=current.get(ident)
            if element is None:shape._element.getparent().remove(shape._element);changed=True;touched_slides.add(slide.slide_id);continue
            entries[ident]=dict(name=binding['name'],shapeId=shape.shape_id,type=element['type'],path=binding['path'])
            table=binding.get('tableSource')
            if table and element['type']=='table' and element['rows']==old_object['rows'] and source_still_current(root,spec,snapshot,table):
                entries[ident]['tableSource']=table
            shape_changed=element!=old_object if element['type']!='chart' else {k:v for k,v in element.items() if k!='showValues'}!={k:v for k,v in old_object.items() if k!='showValues'}
            if shape_changed or (element['type']=='text' and spec['theme']['textStyles'][element['style']]!=snapshot['theme']['textStyles'][old_object['style']]):
                changed=True;touched_slides.add(slide.slide_id)
                if element.get('text')!=old_object.get('text') and shape.has_text_frame:replace_text(shape.text_frame,element.get('text',''))
                if element['boxPt']!=old_object['boxPt']:
                    sx,sy,ox,oy=binding['transform'];box=element['boxPt'];shape.left=Pt((box['x']-ox)/sx);shape.top=Pt((box['y']-oy)/sy);shape.width=Pt(box['w']/sx);shape.height=Pt(box['h']/sy)
                if element['type']=='text':
                    style=spec['theme']['textStyles'][element['style']];old_style=snapshot['theme']['textStyles'][old_object['style']]
                    for paragraph in shape.text_frame.paragraphs:
                        for run in paragraph.runs:
                            for key,attr in [('fontSize','size'),('fontFamily','name'),('bold','bold'),('italic','italic'),('underline','underline')]:
                                if style.get(key)!=old_style.get(key):setattr(run.font,attr,Pt(style[key]) if key=='fontSize' else style.get(key,False))
                            if style['color']!=old_style['color']:run.font.color.rgb=RGBColor.from_string(spec['theme']['colors'].get(style['color'],style['color']))
                        if style['align']!=old_style['align']:paragraph.alignment={'left':1,'center':2,'right':3}[style['align']]
                if element['type']=='table' and element['rows']!=old_object['rows']:
                    if len(element['rows'])!=len(shape.table.rows) or len(element['rows'][0])!=len(shape.table.columns):raise ValueError('复杂表格结构请在PowerPoint/WPS中调整后重新导入')
                    for i,row in enumerate(element['rows']):
                        for j,value in enumerate(row):
                            if str(value)!=shape.table.cell(i,j).text:replace_text(shape.table.cell(i,j).text_frame,str(value))
                if element['type']=='image' and element['assetRef']!=old_object['assetRef']:raise ValueError('导入稿图片替换请在PowerPoint/WPS中完成后重新导入')
            if element['type']=='chart':
                if element.get('showValues') is not None and element.get('showValues')!=old_object.get('showValues'):
                    for plot in shape.chart.plots:
                        plot.has_data_labels=element['showValues']
                        if element['showValues']:plot.data_labels.show_value=True
                    touched.add(str(shape.chart.part.partname).lstrip('/'));changed=True
                data=next(d for d in spec['datasets'] if d['datasetId']==element['dataRef']);previous=next(d for d in snapshot['datasets'] if d['datasetId']==old_object['dataRef'])
                if data!=previous:
                    chart_data=CategoryChartData();chart_data.categories=data['categories']
                    for series in data['series']:chart_data.add_series(series['name'],series['values'])
                    shape.chart.replace_data(chart_data);data_changed=changed=True
        if set(current)-set(old):raise ValueError('导入稿新增对象请在PowerPoint/WPS中完成；AI可修改现有文字、位置和样式')
        mapping[page['slideId']]=dict(elements=entries)
    output=destination/'deck.pptx'
    if not changed:shutil.copyfile(base,output)
    else:
        stream=BytesIO();deck.save(stream);stream.seek(0)
        slide_parts={original_parts[ident]:str(native[ident].part.partname).lstrip('/') for ident in touched_slides}
        with zipfile.ZipFile(base) as original,zipfile.ZipFile(stream) as revised,zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as result:
            revised_names=set(revised.namelist())
            for item in original.infolist():
                name=item.filename;revised_name=slide_parts.get(name,name)
                use_revised=name in slide_parts or name in touched or data_changed and name.startswith(('ppt/charts/','ppt/embeddings/'))
                if use_revised and revised_name not in revised_names:raise ValueError('导入稿编辑后的原生部件缺失: '+revised_name)
                result.writestr(item,revised.read(revised_name) if use_revised else original.read(name))
    write_bytes(destination/'compiler.log',b'Office original preserved; applied only mapped object changes.\n')
    return dict(schemaVersion=1,deckId=spec['deck']['deckId'],revision=spec['deck']['revision'],slides=[dict(slideId=p['slideId'],**mapping[p['slideId']]) for p in spec['deck']['slides']])


def desktop_sync_input(root,build_id,token):
    """Only sync a copy against the exact project version it was opened from."""
    from .compiler import find_build
    root=Path(root);build=find_build(root,build_id);folder=root/'desktop-edit'/build_id
    baseline=folder/'baseline.json'
    if not baseline.is_file():raise ValueError('桌面副本缺少版本基线，请另存为新文件后手动导入')
    value=read_json(baseline)
    if value.get('buildId')!=build_id or value.get('buildSha256')!=sha256(build/'deck.pptx'):raise ValueError('桌面副本基线不匹配，请另存为新文件后手动导入')
    if value.get('projectToken')!=token or sha256(root/'project.json')!=token:
        from .agent.mutation import ProjectConflict
        raise ProjectConflict('桌面副本打开后网页文稿已变化；为避免覆盖新稿，请另存副本并比较后再导入。')
    return contained(root,'desktop-edit/'+build_id+'/演示文稿.pptx')


def open_in_desktop(root,build_id,application):
    from .compiler import find_build
    import subprocess
    build=find_build(root,build_id);receipt=read_json(build/'build.json');file=build/'deck.pptx'
    if sha256(file)!=receipt['outputSha256']:raise ValueError('当前文件已改变，请重新构建')
    folder=Path(root)/'desktop-edit'/build_id;folder.mkdir(parents=True,exist_ok=True);copy=folder/'演示文稿.pptx'
    baseline=folder/'baseline.json'
    if copy.exists() and not baseline.is_file():raise ValueError('旧桌面副本没有版本基线，请另存文件后重新打开，避免覆盖未同步修改')
    if not copy.exists():
        frozen=read_json(build/'project.json');native=Presentation(file)
        if len(native.slides)!=len(frozen['deck']['slides']):raise ValueError('构建页数与项目快照不一致')
        shutil.copyfile(file,copy)
        write_json(baseline,dict(buildId=build_id,buildSha256=sha256(file),projectToken=sha256(build/'project.json'),
            slideIds={str(slide.slide_id):page['slideId'] for slide,page in zip(native.slides,frozen['deck']['slides'])}))
    if application=='default':os.startfile(copy)
    else:
        import winreg
        executable=None;app='POWERPNT.EXE' if application=='powerpoint' else 'wpp.exe' if application=='wps' else None
        if app is None:raise ValueError('请选择 PowerPoint、WPS 或系统默认程序')
        for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive,'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\'+app) as key:executable=winreg.QueryValue(key,None)
            except OSError:continue
        if not executable:raise ValueError('未找到所选应用，请下载PPTX后打开，或选择系统默认程序')
        subprocess.Popen([executable,str(copy)])
    return dict(status='opened',buildId=build_id,message='已打开独立编辑副本，保存后可同步修改或导入PPTX。')


def inspect_office_package(file,spec,mapping):
    from .audit import chart_data
    from .compiler import NS, relationships
    with zipfile.ZipFile(file) as archive:
        if archive.testzip():raise ValueError('PPTX ZIP 文件损坏')
    deck=Presentation(file)
    if len(deck.slides)!=len(spec['deck']['slides']):raise ValueError('Office 稿页数与当前规格不一致')
    counts={};pages=[];charts=[]
    datasets={d['datasetId']:d for d in spec['datasets']}
    for native,page,record in zip(deck.slides,spec['deck']['slides'],mapping['slides']):
        for element in page['elements']:
            shape=find_shape(native,record['elements'][element['id']]['path']);kind=element['type'];counts[kind]=counts.get(kind,0)+1
            if kind=='text' and shape.text!=element['text']:raise ValueError('Office 文字与当前修改不一致：'+element['id'])
            if kind=='table' and [[cell.text for cell in row.cells] for row in shape.table.rows]!=element['rows']:
                raise ValueError('Office 表格与当前修改不一致：'+element['id'])
            if kind=='chart':
                with zipfile.ZipFile(file) as archive:
                    part=str(native.part.partname).lstrip('/')
                    ref=shape._element.find('.//c:chart',{**NS,'c':'http://schemas.openxmlformats.org/drawingml/2006/chart'})
                    charts.append(chart_data(archive,relationships(archive,part)[ref.get('{'+NS['r']+'}id')],datasets[element['dataRef']]))
        pages.append(dict(slideId=page['slideId'],objects=len(page['elements'])))
    return dict(slides=pages,charts=charts,counts=counts,officeOriginalPreserved=True)
