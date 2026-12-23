"""Adapt declared content slots; original PPTX remains the design authority.

Reuses the pinned slide cloner and existing native SVG/chart/table exporter.
Only declared source objects can be replaced; no opaque page reconstruction.
"""
import base64,mimetypes,posixpath,sys,zipfile
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from lxml import etree as E
from pydantic import Field
from pptx.util import Pt
from ..contracts import Model,Id
from ..runtime import APP
from .native_template import TextFill,fill_slide,slide_catalog,NS
from .native_workspace import NativeObject

REL='http://schemas.openxmlformats.org/package/2006/relationships'
CT='http://schemas.openxmlformats.org/package/2006/content-types'


class TemplatePage(Model):
    slideId:Id
    blueprintRevision:str|None=None
    sourceSlide:int=Field(ge=1)
    explanation:str
    texts:list[TextFill]
    replaceShapeIds:list[int]=Field(default_factory=list)
    allowFullCanvas:bool=Field(default=False,exclude_if=lambda value:not value)
    svg:str=''
    nativeObjects:list[NativeObject]=Field(default_factory=list)


class TemplateView(Model):
    sourceSlide:int=Field(ge=1)


def has_slide_background(pack,source_slide):
    """Only explicit slide-level backgrounds can be reused as backgroundRef."""
    from pptx import Presentation
    deck=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])))
    return deck.slides[source_slide-1]._element.find('p:cSld/p:bg',NS) is not None


def catalog(pack,*,include_objects=False):
    profiles={p['sourceSlide']:p for p in pack['adaptation']['pages']}
    pages=[{**p,**profiles[p['sourceSlide']]} for p in slide_catalog(base64.b64decode(pack['nativePptxData'])) if p['sourceSlide'] in profiles]
    if include_objects:
        from pptx import Presentation
        deck=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])))
        for page in pages:
            slide=deck.slides[page['sourceSlide']-1]
            page['objects']=[dict(shapeId=shape.shape_id,name=shape.name,type=str(shape.shape_type),boxPt=dict(x=round(shape.left.pt,2),y=round(shape.top.pt,2),w=round(shape.width.pt,2),h=round(shape.height.pt,2))) for shape in slide.shapes]
    for page in pages:
        overrides={o['shapeId']:o for o in page.get('textBoxOverrides',[])}
        for row in page['texts']:
            edit=overrides.get(row['shapeId'],{})
            if 'widthPt' in edit:
                row['effectiveBoxPt']={**row['boxPt'],'w':round(edit['widthPt']*row['groupScale'][0],2)}
    return pages


def validate_matched_objects(pack, page, profile):
    """Require every remaining sample text, including text nested in groups."""
    removed = set(page.replaceShapeIds)
    protected = set(profile.get('protectedTopLevelShapeIds', []))
    if removed & protected or not removed <= set(profile.get('replaceableShapeIds', [])):
        raise ValueError('只能移除原版已声明可替换的对象')
    if page.allowFullCanvas:
        raise ValueError('复用原版时只能在声明的内容区域内新增对象')
    with zipfile.ZipFile(BytesIO(base64.b64decode(pack['nativePptxData']))) as archive:
        root = E.fromstring(archive.read(f'ppt/slides/slide{page.sourceSlide}.xml'))
    required = set()
    for obj in root.find('p:cSld/p:spTree', NS):
        ident = obj.find('.//p:cNvPr', NS)
        if ident is None or int(ident.get('id')) in removed | protected:
            continue
        for shape in obj.iter('{'+NS['p']+'}sp'):
            body = shape.find('p:txBody', NS)
            if body is not None and ''.join(body.itertext()).strip():
                required.add(int(shape.find('p:nvSpPr/p:cNvPr', NS).get('id')))
    actual = {t.shapeId for t in page.texts}
    if required != actual or len(actual) != len(page.texts):
        raise ValueError(f'请逐一填写保留的原生文字对象。缺少 {sorted(required-actual)}，多余 {sorted(actual-required)}，ID 不可重复')


def validate_page(pack,page,*,explicit_objects=False):
    profile=next((p for p in pack['adaptation']['pages'] if p['sourceSlide']==page.sourceSlide),None)
    if not profile:raise ValueError('请选择本套模板已声明的实际页面')
    if explicit_objects:
        from pptx import Presentation
        deck=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])))
        known={shape.shape_id for shape in deck.slides[page.sourceSlide-1].shapes}
        if len(page.replaceShapeIds)!=len(set(page.replaceShapeIds)) or not set(page.replaceShapeIds)<=known:raise ValueError('请选择原页实际存在的顶层对象ID')
    elif page.allowFullCanvas or not set(page.replaceShapeIds)<=set(profile.get('replaceableShapeIds',[])):
        raise ValueError('只能替换适配清单中明确声明的内容对象；原版设计层保持')
    if page.nativeObjects and not page.svg:raise ValueError('原生图表/表格需要SVG中的对应占位标记')
    if page.svg:
        root=E.fromstring(page.svg.encode(),E.XMLParser(resolve_entities=False,no_network=True))
        if not root.get('viewBox'):root.set('viewBox','0 0 '+' '.join(map(str,pack['adaptation'].get('canvas',[1280,720]))))
        root.set('lang',root.get('lang','zh-CN'))
        root.set('font-family',root.get('font-family',pack.get('theme',{}).get('typography',{}).get('body','Microsoft YaHei')))
        # Guard the actual template content area, not a universal header/footer frame.
        region=([0,0,*pack['adaptation'].get('canvas',[1280,720])] if explicit_objects and page.allowFullCanvas else profile.get('contentBox'))
        if not region:raise ValueError('本页尚未声明新增内容区域；请填充原文字对象')
        x,y,w,h=region
        objects={item.id:item for item in page.nativeObjects}
        for node in root:
            if not isinstance(node.tag,str):continue
            bounds=node.get('data-pptx-bounds')
            if E.QName(node).localname in ('defs','metadata','title','desc'):continue
            item=objects.get(node.get('data-workbench-object'))
            if not bounds and item:
                bounds=' '.join(str(v) for v in (item.box.x,item.box.y,item.box.w,item.box.h))
                node.set('data-pptx-bounds',bounds)
            if not bounds:raise ValueError('新增内容根组需要实际data-pptx-bounds，用于保护原版区域')
            bx,by,bw,bh=map(float,bounds.replace(',',' ').split())
            if bx<x-.5 or by<y-.5 or bx+bw>x+w+.5 or by+bh>y+h+.5:raise ValueError('新增内容超出本模板声明的内容区域')
        page.svg=E.tostring(root,encoding='unicode')
    return profile


def normalize_content_type_defaults(types):
    """OPC Default extensions compare case-insensitively, including cloned parts."""
    defaults={}
    for node in list(types):
        if E.QName(node).localname!='Default':continue
        extension=node.get('Extension','').lower()
        standard=mimetypes.guess_type('part.'+extension,strict=False)[0]
        if standard and node.get('ContentType','').lower()=='image/.'+extension:
            node.set('ContentType',standard)
        if extension not in defaults:
            defaults[extension]=node
            continue
        existing=defaults[extension]
        old_type=existing.get('ContentType','').lower()
        new_type=node.get('ContentType','').lower()
        if old_type!=new_type:
            raise ValueError('内容类型扩展名冲突，无法确定安全类型: '+extension)
        types.remove(node)
    return types


def _rels(part):
    return posixpath.join(posixpath.dirname(part),'_rels',posixpath.basename(part)+'.rels')


def graft_content(entries,overlay,slide_map,independent_pages=(),preserve_background=()):
    """Copy reachable native OOXML objects, including charts and their workbooks.

    Imported parts get a separate namespace; original media/master/layout/theme bytes
    are never rewritten. This is package plumbing, not another PPT authoring engine.
    """
    with zipfile.ZipFile(overlay) as source:
        types=E.fromstring(entries['[Content_Types].xml']);incoming=E.fromstring(source.read('[Content_Types].xml'))
        defaults={v.get('Extension'):v.get('ContentType') for v in incoming if E.QName(v).localname=='Default'}
        overrides={v.get('PartName').lstrip('/'):v.get('ContentType') for v in incoming if E.QName(v).localname=='Override'}
        copied={}
        def copy_part(part):
            if part in copied:return copied[part]
            dest=posixpath.join(posixpath.dirname(part),'adapted-'+posixpath.basename(part));copied[part]=dest
            if dest in entries:raise ValueError('适配包资源命名冲突')
            entries[dest]=source.read(part)
            E.SubElement(types,'{'+CT+'}Override',PartName='/'+dest,ContentType=overrides.get(part) or defaults[part.rsplit('.',1)[-1]])
            relname=_rels(part)
            if relname in source.namelist():
                root=E.fromstring(source.read(relname))
                for rel in root:
                    if rel.get('TargetMode')=='External':continue
                    target=posixpath.normpath(posixpath.join(posixpath.dirname(part),rel.get('Target')))
                    rel.set('Target',posixpath.relpath(copy_part(target),posixpath.dirname(dest)))
                entries[_rels(dest)]=E.tostring(root,xml_declaration=True,encoding='utf-8')
            return dest
        for index,output_index in enumerate(slide_map,1):
            part=f'ppt/slides/slide{output_index}.xml';root=E.fromstring(entries[part]);tree=root.find('p:cSld/p:spTree',NS)
            overlay_part=f'ppt/slides/slide{index}.xml';other=E.fromstring(source.read(overlay_part))
            if output_index in independent_pages:
                for shape in list(tree):
                    if E.QName(shape).localname not in ('nvGrpSpPr','grpSpPr'):tree.remove(shape)
                root.set('showMasterSp','0')
                if output_index not in preserve_background:
                    current_bg=root.find('p:cSld/p:bg',NS)
                    if current_bg is not None:current_bg.getparent().remove(current_bg)
                    incoming_bg=other.find('p:cSld/p:bg',NS)
                    if incoming_bg is not None:root.find('p:cSld',NS).insert(0,deepcopy(incoming_bg))
                timing=root.find('p:timing',NS)
                if timing is not None:root.remove(timing)
            relroot=E.fromstring(entries[_rels(part)])
            relationships={r.get('Id'):r for r in E.fromstring(source.read(_rels(overlay_part)))}
            remap={};next_id=max(int(n.get('id')) for n in root.findall('.//p:cNvPr',NS))+1
            shapes=[deepcopy(shape) for shape in other.find('p:cSld/p:spTree',NS) if E.QName(shape).localname not in ('nvGrpSpPr','grpSpPr')]
            ids={}
            for shape in shapes:
                for node in shape.findall('.//p:cNvPr',NS):
                    original=node.get('id')
                    if original in ids:raise ValueError('叠加页含重复对象ID')
                    ids[original]=str(next_id);node.set('id',str(next_id));next_id+=1
            for shape in shapes:
                for node in shape.xpath('.//a:stCxn|.//a:endCxn',namespaces=NS):
                    old=node.get('id')
                    if old not in ids:raise ValueError('连接线端点未指向叠加页内对象')
                    node.set('id',ids[old])
                for n in shape.iter():
                    for key,value in list(n.attrib.items()):
                        if not key.startswith('{'+NS['r']+'}'):continue
                        if value not in remap:
                            rel=deepcopy(relationships[value]);new='rIdAdapted'+str(len(remap)+1);remap[value]=new;rel.set('Id',new)
                            if rel.get('TargetMode')!='External':
                                target=posixpath.normpath(posixpath.join(posixpath.dirname(overlay_part),rel.get('Target')))
                                rel.set('Target',posixpath.relpath(copy_part(target),posixpath.dirname(part)))
                            relroot.append(rel)
                        n.set(key,remap[value])
                tree.append(shape)
            entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
            entries[_rels(part)]=E.tostring(relroot,xml_declaration=True,encoding='utf-8',standalone=True)
        entries['[Content_Types].xml']=E.tostring(types,xml_declaration=True,encoding='utf-8')


def validate_overlay_geometry(pack,pages,overlay,overlay_pages):
    """Check actual emitted native objects, not model-declared group bounds."""
    from pptx import Presentation
    from .native_template import NS
    from ..office_bridge import walk_native_shapes
    source=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])))
    deck=Presentation(overlay)
    if (source.slide_width,source.slide_height)!=(deck.slide_width,deck.slide_height):
        raise ValueError('模板与SVG原生页画布尺寸不一致；当前不支持该尺寸的混排')
    canvas=pack['adaptation'].get('canvas',[1280,720]);sx=source.slide_width.pt/canvas[0];sy=source.slide_height.pt/canvas[1]
    if len(deck.slides)!=len(overlay_pages):raise ValueError('叠加页数与页面映射不一致')
    for slide,number in zip(deck.slides,overlay_pages):
        page=pages[number-1]
        if page.get('pageMode')=='svg-native' or page.get('allowFullCanvas'):region=[0,0,*canvas]
        else:
            profile=next(p for p in pack['adaptation']['pages'] if p['sourceSlide']==page['sourceSlide'])
            region=profile.get('contentBox')
            if not region:raise ValueError('模板页缺少允许叠加的内容区域')
        x,y,w,h=region;left,top,right,bottom=x*sx,y*sy,(x+w)*sx,(y+h)*sy
        # Rotated/flipped groups require a transform-aware importer; reject them
        # rather than report a false geometric pass.
        for group in slide._element.xpath('.//p:grpSp'):
            transform=group.find('p:grpSpPr/a:xfrm',NS)
            if transform is not None and (int(transform.get('rot','0')) or transform.get('flipH') in ('1','true') or transform.get('flipV') in ('1','true')):
                raise ValueError('叠加页含旋转或翻转组合，当前无法可靠核验实际区域')
        for shape,_,transform,bounds in walk_native_shapes(slide.shapes):
            if bounds is None:raise ValueError('叠加对象缺少可核验几何')
            bx,by,bw,bh=bounds
            rotation=float(getattr(shape,'rotation',0) or 0)
            if rotation:
                if abs(transform[0]-transform[1])>1e-9:raise ValueError('非等比组合内的旋转对象无法可靠核验实际区域')
                import math
                radians=math.radians(rotation);rw=abs(bw*math.cos(radians))+abs(bh*math.sin(radians));rh=abs(bw*math.sin(radians))+abs(bh*math.cos(radians));bx+=(bw-rw)/2;by+=(bh-rh)/2;bw,bh=rw,rh
            if bx<left-0.5 or by<top-0.5 or bx+bw>right+0.5 or by+bh>bottom+0.5:
                raise ValueError('叠加页实际原生对象超出允许区域: '+str(shape.name))


def crop_for_frame(size,frame):
    """Return centered crop fractions for a native picture frame."""
    aspect=(size[0]/size[1])/(frame.width/frame.height)
    horizontal=max(0,(1-1/aspect)/2)
    vertical=max(0,(1-aspect)/2)
    return horizontal,vertical,1-horizontal,1-vertical


def bind_photo(slide,shape_id,image,*,alt_text=None):
    """Replace a native picture while retaining its frame and package design."""
    from pptx.parts.image import Image,ImagePart
    from pptx.opc.packuri import PackURI
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.oxml.ns import qn
    matches=[shape for shape in slide.shapes if shape.shape_id==shape_id]
    if len(matches)!=1 or matches[0].shape_type!=MSO_SHAPE_TYPE.PICTURE:
        raise ValueError("Picture slot must be an actual top-level native picture")
    shape=matches[0];element=shape._element;blip_fill=element.find('p:blipFill',NS)
    blip=blip_fill.find('a:blip',NS) if blip_fill is not None else None
    if blip is None:raise ValueError("Picture slot has no native image relationship")
    picture=Image.from_blob(image);package=slide.part.package
    digest=sha256(image).hexdigest();ext=picture.ext
    partnames={str(part.partname) for part in package.iter_parts()}
    stem='picture-'+digest[:20];name=f'/ppt/media/{stem}.{ext}';suffix=1;existing=None
    while name in partnames:
        existing=next(part for part in package.iter_parts() if str(part.partname)==name)
        if existing.blob==image:break
        name=f'/ppt/media/{stem}-{suffix}.{ext}';suffix+=1;existing=None
    if existing is None:
        image_part=ImagePart(PackURI(name),picture.content_type,package,image,picture.filename)
    else:image_part=existing
    embed=qn('r:embed');old={node.get(embed) for node in blip.iter() if node.get(embed)}
    rid=slide.part.relate_to(image_part,'http://schemas.openxmlformats.org/officeDocument/2006/relationships/image')
    blip.set(embed,rid)
    # Remove WDP editing layers and image effects but keep the native fill/frame.
    for child in list(blip):blip.remove(child)
    transform=element.find('p:spPr/a:xfrm',NS)
    if transform is not None:
        transform.attrib.pop('flipH',None);transform.attrib.pop('flipV',None)
    if alt_text is not None:element.find('p:nvPicPr/p:cNvPr',NS).set('descr',alt_text)
    left,top,right,bottom=crop_for_frame(picture.size,shape)
    src=blip_fill.find('a:srcRect',NS)
    if src is None:src=E.Element('{'+NS['a']+'}srcRect');blip.addnext(src)
    for key,value in (('l',left),('t',top),('r',1-right),('b',1-bottom)):
        if value:src.set(key,str(round(value*100000)))
        else:src.attrib.pop(key,None)
    if not src.attrib:blip_fill.remove(src)
    referenced={value for node in slide._element.iter() for key,value in node.attrib.items() if key.startswith('{'+NS['r']+'}')}
    for old_rid in old:
        if old_rid not in referenced and old_rid in slide.part.rels:slide.part.drop_rel(old_rid)


def bind_pictures(deck,pages,profiles,assets):
    """Bind requested assets only to declared, unprotected native picture slots."""
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    profile_map={profile['sourceSlide']:profile for profile in profiles}
    for index,page in enumerate(pages):
        requests=page.get('pictureFills') or []
        profile=profile_map.get(page['sourceSlide'])
        if not requests and (not profile or not profile.get('pictureSlots') or page.get('pageMode')=='svg-native'):continue
        if profile is None:raise ValueError("Picture page has no template adaptation profile")
        declared={slot['shapeId'] for slot in profile.get('pictureSlots',[])}
        protected=set(profile.get('protectedTopLevelShapeIds',[]))
        from ..office_bridge import walk_native_shapes
        slide=deck.slides[index]
        top_level={shape.shape_id:shape for shape in slide.shapes}
        actual={shape.shape_id:shape for shape,_,_,_ in walk_native_shapes(slide.shapes)}
        for request in requests:
            shape_id=request['shapeId'];asset_id=request['assetId']
            if shape_id not in declared or shape_id in protected:
                raise ValueError("Picture replacement requires a declared, unprotected native slot")
            if shape_id not in top_level or top_level[shape_id].shape_type!=MSO_SHAPE_TYPE.PICTURE:
                raise ValueError("Picture slot must be an actual top-level native picture")
            if asset_id not in assets or not isinstance(assets[asset_id],bytes):
                raise ValueError("Picture assets must be supplied as verified original bytes")
            bind_photo(slide,shape_id,assets[asset_id],alt_text=request.get('altText',''))
        title_id=profile.get('title')
        if profile.get('titleWidthPt') and title_id in actual:
            title=actual[title_id];center=title.left+title.width//2
            title.width=Pt(profile['titleWidthPt']);title.left=center-title.width//2
        for shape_id,ink in profile.get('bodyInk',{}).items():
            shape=actual.get(int(shape_id))
            if shape is not None and shape.has_text_frame:
                color=RGBColor.from_string(ink)
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:run.font.color.rgb=color


def _sync_bound_pages(entries,saved,slide_count):
    """Merge changed slides, relationships and media without overwriting media."""
    with zipfile.ZipFile(saved) as archive:
        names=set(archive.namelist())
        for index in range(1,slide_count+1):
            part=f'ppt/slides/slide{index}.xml';relpart=_rels(part)
            if part not in names:continue
            root=E.fromstring(archive.read(part))
            rels=E.fromstring(archive.read(relpart)) if relpart in names else E.Element('{'+REL+'}Relationships')
            for rel in rels:
                if rel.get('TargetMode')=='External' or (not rel.get('Type','').endswith('/image') and not rel.get('Type','').endswith('/hdphoto')):continue
                target=posixpath.normpath(posixpath.join(posixpath.dirname(part),rel.get('Target'))).lstrip('/')
                if target not in names:continue
                blob=archive.read(target)
                if target in entries and entries[target]!=blob:
                    base,ext=posixpath.splitext(posixpath.basename(target));digest=sha256(blob).hexdigest()[:20]
                    candidate=f'ppt/media/{base}-{digest}{ext}';number=1
                    while candidate in entries and entries[candidate]!=blob:
                        candidate=f'ppt/media/{base}-{digest}-{number}{ext}';number+=1
                    target=candidate;rel.set('Target',posixpath.relpath(target,posixpath.dirname(part)))
                entries[target]=blob
            entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
            if relpart in names:entries[relpart]=E.tostring(rels,xml_declaration=True,encoding='utf-8')
        types=E.fromstring(entries['[Content_Types].xml']);incoming=E.fromstring(archive.read('[Content_Types].xml'))
        known={(node.tag,node.get('PartName') or node.get('Extension')) for node in types}
        for node in incoming:
            key=(node.tag,node.get('PartName') or node.get('Extension'))
            if key not in known and (not node.get('PartName') or node.get('PartName').lstrip('/') in entries):
                types.append(deepcopy(node));known.add(key)
        entries['[Content_Types].xml']=E.tostring(types,xml_declaration=True,encoding='utf-8')


def compose(pack,pages,folder,overlay=None,overlay_pages=(),outline=(),*,strict_geometry=False,picture_assets=None):
    if overlay and strict_geometry:validate_overlay_geometry(pack,pages,overlay,overlay_pages)
    sys.path.insert(0,str(APP/'vendor/ppt-master/scripts'))
    from pptx_ooxml.clone import clone_presentation_slides
    folder.mkdir(parents=True,exist_ok=True);source=folder/'original.pptx';source.write_bytes(base64.b64decode(pack['nativePptxData']))
    target=folder/'adapted.pptx'
    clone_presentation_slides(source,tuple(p['sourceSlide'] for p in pages),target)
    with zipfile.ZipFile(target) as archive:entries={n:archive.read(n) for n in archive.namelist()}
    for index,page in enumerate(pages,1):
        if page.get('pageMode')=='svg-native':continue
        part=f'ppt/slides/slide{index}.xml';root=E.fromstring(fill_slide(entries[part],page['texts'],complete=not page.get('explicitObjects',False)))
        removed=set(page['replaceShapeIds']);discarded=set()
        for shape in list(root.find('p:cSld/p:spTree',NS)):
            ident=shape.find('.//p:cNvPr',NS)
            if ident is not None and int(ident.get('id')) in removed:
                for node in shape.iter():discarded.update(v for k,v in node.attrib.items() if k.startswith('{'+NS['r']+'}'))
                shape.getparent().remove(shape)
        # The current production route delivers static editable slides. A source
        # animation cannot keep targeting a replaced sample object: Office rejects
        # such packages even though XML parsers can read them.
        timing=root.find('p:timing',NS)
        if timing is not None and removed:root.remove(timing)
        relroot=E.fromstring(entries[_rels(part)])
        referenced={value for node in root.iter() for key,value in node.attrib.items() if key.startswith('{'+NS['r']+'}')}
        for rel in list(relroot):
            if rel.get('Id') in discarded and rel.get('Id') not in referenced:relroot.remove(rel)
        entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
        entries[_rels(part)]=E.tostring(relroot,xml_declaration=True,encoding='utf-8',standalone=True)
        profile=next(p for p in pack['adaptation']['pages'] if p['sourceSlide']==page['sourceSlide'])
        for edit in profile.get('textBoxOverrides',[]):
            if edit['shapeId'] in removed:continue
            shape=next(s for s in root.findall('.//p:sp',NS) if s.find('p:nvSpPr/p:cNvPr',NS).get('id')==str(edit['shapeId']))
            transform=shape.find('p:spPr/a:xfrm',NS)
            if 'widthPt' in edit:transform.find('a:ext',NS).set('cx',str(round(edit['widthPt']*12700)))
            if edit.get('name'):shape.find('p:nvSpPr/p:cNvPr',NS).set('name',edit['name'])
        entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
    if overlay:graft_content(entries,overlay,overlay_pages,{i for i,p in enumerate(pages,1) if p.get('pageMode')=='svg-native'},{i for i,p in enumerate(pages,1) if p.get('preserveTemplateBackground')})
    # Notes are actual OOXML notes, not just project metadata. Keep every source
    # design part byte-for-byte; take only note-related changes from python-pptx.
    photo_profiles = {profile['sourceSlide'] for profile in pack['adaptation']['pages'] if profile.get('pictureSlots')}
    apply_photo_style = any((picture_assets and page.get('pictureFills')) or (page['sourceSlide'] in photo_profiles and
                            page.get('pageMode') != 'svg-native') for page in pages)
    if outline or apply_photo_style:
        from pptx import Presentation
        stream=BytesIO()
        with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as archive:
            for name,data in entries.items():archive.writestr(name,data)
        deck=Presentation(BytesIO(stream.getvalue()))
        if apply_photo_style:
            bind_pictures(deck,pages,pack['adaptation'].get('pages',[]),picture_assets or {})
        for slide,page,fill in zip(deck.slides,outline,pages):
            slide.notes_slide.notes_text_frame.text=page.get('notes','')+'\n\n来源与适配依据保存在任务收据中。'
        saved=BytesIO();deck.save(saved)
        with zipfile.ZipFile(saved) as notes:
            for name in notes.namelist():
                if name.startswith(('ppt/notesSlides/','ppt/notesMasters/','ppt/slides/_rels/')) or name not in entries:entries[name]=notes.read(name)
            for part,tag in [('ppt/presentation.xml','p:notesMasterIdLst')]:
                old=E.fromstring(entries[part]);new=E.fromstring(notes.read(part)).find(tag,NS)
                if new is not None and old.find(tag,NS) is None:
                    masters=old.find('p:sldMasterIdLst',NS);old.insert(list(old).index(masters)+1 if masters is not None else 0,new)
                    entries[part]=E.tostring(old,xml_declaration=True,encoding='utf-8')
            entries['ppt/_rels/presentation.xml.rels']=notes.read('ppt/_rels/presentation.xml.rels')
            types=E.fromstring(entries['[Content_Types].xml']);known={(v.tag,v.get('PartName') or v.get('Extension')) for v in types}
            for node in E.fromstring(notes.read('[Content_Types].xml')):
                if (node.tag,node.get('PartName') or node.get('Extension')) not in known:types.append(node)
            entries['[Content_Types].xml']=E.tostring(types,xml_declaration=True,encoding='utf-8')
        # Apply picture relationship/media sync after importing the note-related package parts.
        if apply_photo_style:
            _sync_bound_pages(entries,saved,len(pages))
    # Drop dependencies of replaced sample charts; never leave sample workbooks
    # masquerading as the final editable business data.
    reachable=set()
    def visit(part):
        if part in reachable or (part and part not in entries):return
        reachable.add(part);relname=_rels(part) if part else '_rels/.rels'
        if relname not in entries:return
        reachable.add(relname)
        for rel in E.fromstring(entries[relname]):
            if rel.get('TargetMode')=='External':continue
            visit(posixpath.normpath(posixpath.join(posixpath.dirname(part),rel.get('Target'))).lstrip('/'))
    visit('');reachable.add('[Content_Types].xml')
    entries={k:v for k,v in entries.items() if k in reachable}
    types=E.fromstring(entries['[Content_Types].xml'])
    for node in list(types):
        if node.get('PartName') and node.get('PartName').lstrip('/') not in entries:types.remove(node)
    normalize_content_type_defaults(types)
    entries['[Content_Types].xml']=E.tostring(types,xml_declaration=True,encoding='utf-8')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
        for name,data in entries.items():archive.writestr(name,data)
    return target
