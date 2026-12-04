"""Prove actual generated PPTX retained original design parts, independently of model opinions."""
from pathlib import Path
import argparse,json,zipfile,posixpath,hashlib,sys,time
from lxml import etree as E


def adaptation_fidelity(source,actual,filled,profile):
    """Check declared content replacements; do not demand a fill-only package."""
    ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
    def semantic(node):
        return [node.tag,sorted(node.attrib.items()),node.text.strip() if node.text and node.text.strip() else '',[semantic(c) for c in node if isinstance(c.tag,str)]]
    def design(node,overrides):
        import copy
        node=copy.deepcopy(node)
        for shape in node.iter():
            if E.QName(shape).localname!='sp':continue
            ident=shape.find('p:nvSpPr/p:cNvPr',ns)
            if ident is not None and int(ident.get('id')) in overrides:
                ident.attrib.pop('name',None);ext=shape.find('p:spPr/a:xfrm/a:ext',ns)
                if ext is not None:ext.attrib.pop('cx',None)
        for body in node.findall('.//p:txBody',ns):body.getparent().remove(body)
        return semantic(node)
    checked=0;pages=[]
    with zipfile.ZipFile(source) as before,zipfile.ZipFile(actual) as after:
        for i,fill in enumerate(filled,1):
            item=next(p for p in profile['adaptation']['pages'] if p['sourceSlide']==fill['sourceSlide'])
            allowed=set(item.get('replaceableShapeIds',[]));removed=set(fill['replaceShapeIds']);assert removed<=allowed
            old=E.fromstring(before.read(f"ppt/slides/slide{fill['sourceSlide']}.xml"));new=E.fromstring(after.read(f'ppt/slides/slide{i}.xml'))
            def roots(root):return {int(s.find('.//p:cNvPr',ns).get('id')):s for s in root.find('p:cSld/p:spTree',ns) if s.find('.//p:cNvPr',ns) is not None}
            original=roots(old);result=roots(new);overrides={v['shapeId'] for v in item.get('textBoxOverrides',[])}
            for ident,shape in original.items():
                if ident in removed:assert ident not in result;continue
                assert ident in result,('Protected shape missing',i,ident)
                assert design(shape,overrides)==design(result[ident],overrides),('Protected original geometry/fills changed',i,ident)
                checked+=1
            pages.append(dict(page=i,sourceSlide=fill['sourceSlide'],replacedShapeIds=sorted(removed),addedRootObjects=len(set(result)-set(original)),protectedOriginalObjects=len(original)-len(removed)))
        shared=[n for n in before.namelist() if n in after.namelist() and n.startswith(('ppt/media/','ppt/theme/','ppt/slideMasters/','ppt/slideLayouts/'))]
        assert all(before.read(n)==after.read(n) for n in shared),'Original shared design resource changed'
    return dict(status='declared_original_design_preserved',pages=pages,protectedRootObjectsChecked=checked,originalSharedResourcesByteIdentical=len(shared),sourceSha256=hashlib.sha256(Path(source).read_bytes()).hexdigest(),outputSha256=hashlib.sha256(Path(actual).read_bytes()).hexdigest(),textFrameExceptions='Only the explicitly declared title frame width/name; filled text is expected to change.',visualApproval='Requires actual page inspection; structural fidelity is not a visual verdict.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--project');parser.add_argument('--run');parser.add_argument('--directory');parser.add_argument('--profile');parser.add_argument('--source',required=True);parser.add_argument('--output',required=True)
    parser.add_argument('--local-page',type=int,help='Check exactly one original page with zero model calls')
    parser.add_argument('--text',action='append',default=[],help='Explicit original shapeId=new text; repeat for this page only')
    parser.add_argument('--render',action='store_true',help='Also use existing Office renderer and isolated edit probe')
    a=parser.parse_args()
    if a.local_page is not None:
        print(json.dumps(local_page(a),ensure_ascii=False));return
    if a.directory:
        case=Path(a.directory);journal=json.loads((case/'journal.json').read_text(encoding='utf8'));root=Path('aippt-projects')/journal['url'].strip('/').split('/')[-1]
        filled=json.loads((root/'ai-runs'/journal['create']/'codex/authoring/original-adaptation/filled-pages.json').read_text(encoding='utf8'))
        build=root/'builds'/journal.get('finalBuildId',journal.get('refineBuildId',journal['createBuildId']))
        report=adaptation_fidelity(Path(a.source),build/'deck.pptx',filled,json.loads(Path(a.profile).read_text(encoding='utf8')))
        output=Path(a.output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,ensure_ascii=False));return
    if not a.project or not a.run:parser.error('use --directory/--profile or legacy --project/--run')
    root=Path(a.project);folder=root/'ai-runs'/a.run/'upstream-studio/native-template'
    report=json.loads((folder/'quality/polish-report.json').read_text());build=root/'builds'/report['buildId'];filled=json.loads((folder/'filled-pages.json').read_text());source=Path(a.source)
    ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
    with zipfile.ZipFile(source) as original,zipfile.ZipFile(build/'deck.pptx') as actual:
        assert set(original.namelist())==set(actual.namelist()),'Unexpected PPTX part insertion/deletion'
        presentation=E.fromstring(original.read('ppt/presentation.xml'));listing=list(presentation.find('p:sldIdLst',ns))
        relationships={r.get('Id'):r.get('Target') for r in E.fromstring(original.read('ppt/_rels/presentation.xml.rels'))}
        used=[]
        for page in filled:
            slide=listing[page['sourceSlide']-1];name=posixpath.normpath(posixpath.join('ppt',relationships[slide.get('{'+ns['r']+'}id')]))
            before=E.fromstring(original.read(name));after=E.fromstring(actual.read(name))
            for tree in (before,after):
                for text in tree.findall('.//p:txBody',ns):text.getparent().remove(text)
            assert E.tostring(before)==E.tostring(after),'Original design geometry/fills changed: '+name
            used.append(name)
        untouched=[name for name in original.namelist() if name not in {*used,'ppt/presentation.xml'}]
        assert all(original.read(name)==actual.read(name) for name in untouched),'Original media/theme/relationship changed'
        value=dict(status='original_design_preserved',sourceSlides=[p['sourceSlide'] for p in filled],actualPages=len(filled),addedShapes=0,originalGeometryAndFillsUnchanged=True,untouchedParts=len(untouched),mediaThemesRelationshipsByteIdentical=True,sourceSha256=hashlib.sha256(source.read_bytes()).hexdigest(),outputSha256=hashlib.sha256((build/'deck.pptx').read_bytes()).hexdigest(),modelVisualRemainingIssues=len(report['remainingIssues']),modelVisualRounds=len(report['visualRounds']),userVisualApproval=False)
    output=Path(a.output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(value,ensure_ascii=False))

def local_page(args):
    """One real template page, deterministic text patch, existing Office/check/store services."""
    root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'app/src'));sys.path.insert(0,str(root/'app/vendor/ppt-master/scripts'))
    from pptx_ooxml.clone import clone_presentation_slides
    from pptflow.agent.native_template import slide_catalog,compose_pptx,NS
    from pptflow.runtime import runtime,write_json,sha256
    from pptflow.workbench import start_project
    from pptflow.office_bridge import import_pptx
    from pptflow.compiler import build_project,render_project,find_build
    from pptflow.agent.store import TaskStore
    from pptflow.agent.stage_methods import method_context
    from pptflow.checks import check_presentation
    output=Path(args.output).resolve();folder=output.parent
    if output.exists():raise ValueError('该验证结果已存在；请先查看原结果，不覆盖首稿证据')
    source=Path(args.source).resolve();original_catalog=slide_catalog(source.read_bytes())
    if not 1<=args.local_page<=len(original_catalog):raise ValueError('原版页码不存在')
    edits={}
    for text in args.text:
        ident,separator,value=text.partition('=')
        if not separator or int(ident) in edits:raise ValueError('文字替换使用唯一 shapeId=新文字')
        edits[int(ident)]=value
    if not edits:raise ValueError('请明确指定本页要替换的原生文字对象')
    folder.mkdir(parents=True,exist_ok=True);project=folder/'project'
    if (project/'project.json').exists():raise ValueError('验证目录已有项目，请先查看已有结果')
    started=time.monotonic();baseline=folder/'original-page.pptx';clone_presentation_slides(source,(args.local_page,),baseline)
    selection_fidelity=adaptation_fidelity(source,baseline,[dict(sourceSlide=args.local_page,replaceShapeIds=[])],
        dict(adaptation={'pages':[dict(sourceSlide=args.local_page)]}))
    catalog=slide_catalog(baseline.read_bytes())[0]
    known={r['shapeId'] for r in catalog['texts']}
    if not set(edits)<=known:raise ValueError('替换对象不属于当前原页文字')
    fills=[dict(shapeId=r['shapeId'],text=edits.get(r['shapeId'],r['text'])) for r in catalog['texts']]
    # A no-op must preserve the entire already selected native package.
    assert compose_pptx(baseline.read_bytes(),[dict(sourceSlide=1,texts=[dict(shapeId=r['shapeId'],text=r['text']) for r in catalog['texts']])])==baseline.read_bytes()
    config=runtime();config['agentStateDir']=str(folder/'task-state');write_json(folder/'runtime.json',config)
    start_project(project);import_pptx(project,baseline,'原版单页.pptx')
    initial=build_project(project,config)
    if args.render:render_project(project,config,initial['buildId'])
    store=TaskStore(config['agentStateDir']);token=sha256(project/'project.json')
    metadata=dict(filename=source.name,config=config,taskGoal='原生模板单页本地换内容与设计保持验证',stageMethods=method_context('production'),
        executionRoute=dict(id='template-fill',title='原生模板 · 本地单页验证',ruleSources=[],automaticModelRepairs=False),model=None,imageModel=None)
    job,lease=store.create(project,'native-page-local',sha256(baseline),'build',token,b'{}',metadata,'原生模板单页验证')
    def step(name,stage,title,action):
        store.update(project,job['id'],'stage.local',progress=dict(stageId=stage),stage=title)
        store.start_step(project,job['id'],name,title)
        try:value=action()
        except Exception as exc:
            store.update(project,job['id'],'tool.failed',progress=dict(stageId=stage,tool=name,toolStep=name,toolError=str(exc)))
            raise
        services={'local-fill':('native_template.fill_slide','原生 OOXML 文字与样式保持'),
            'local-import':('office_bridge.import_pptx','原生对象导入与映射'),
            'local-build':('build_project','当前 PPTX 构建'),
            'local-office':('render_project','Microsoft PowerPoint 导图与独立编辑探针'),
            'local-office-check':('check_presentation','PPTX / Office 证据检查')}
        tool,service=services[name];value={**value,'tool':tool,'service':service}
        store.finish_step(project,job['id'],name,value,[])
        store.update(project,job['id'],expectedToken=sha256(project/'project.json'))
        return value
    try:
        filled=folder/'filled-page.pptx'
        def fill():
            filled.write_bytes(compose_pptx(baseline.read_bytes(),[dict(sourceSlide=1,texts=fills)]))
            with zipfile.ZipFile(baseline) as before,zipfile.ZipFile(filled) as after:
                changed=[name for name in before.namelist() if before.read(name)!=after.read(name)]
                assert changed==['ppt/slides/slide1.xml'],changed
                old=E.fromstring(before.read(changed[0]));new=E.fromstring(after.read(changed[0]))
                for tree in (old,new):
                    for text in tree.findall('.//a:t',NS):text.text=''
                assert E.tostring(old)==E.tostring(new),'文字之外的样式或设计结构发生变化'
            return dict(status='filled',slideId='P01',changedParts=changed,sourceSlide=args.local_page,modelCalls=0)
        content=step('local-fill','production','原生文字替换与样式保持',fill)
        step('local-import','production','导入单页原生对象映射',lambda:import_pptx(project,filled,'单页内容替换.pptx'))
        built=step('local-build','delivery','构建当前原生文件',lambda:build_project(project,config))
        rendered=step('local-office','delivery','PowerPoint实际导图与编辑保存',lambda:render_project(project,config,built['buildId'],edit_probe=True)) if args.render else {}
        quality=step('local-office-check','delivery','复用PPTX与Office检查',lambda:check_presentation(project,build_id=built['buildId']))
        manifest=json.loads((find_build(project,built['buildId'])/'build.json').read_text(encoding='utf8'))
        pixels=None
        if args.render:
            def image_for(build):
                dest=find_build(project,build);manifest=json.loads((dest/'build.json').read_text(encoding='utf8'))
                return (dest/manifest['files']['render']).parent/'slide-001.png'
            pixels=page_pixel_fidelity(image_for(initial['buildId']),image_for(built['buildId']),
                [r['boxPt'] for r in catalog['texts'] if r['shapeId'] in edits],catalog['canvasPt'])
        report=dict(status='passed' if quality['status']=='passed' else 'needs_attention',pageCount=1,modelCalls=0,sourceSlide=args.local_page,
            sourceSha256=sha256(source),originalBuildId=initial['buildId'],buildId=built['buildId'],project=str(project),
            content=content,quality=quality,originalSelectionFidelity=selection_fidelity,pixelFidelity=pixels,rendered=bool(args.render),officeReport=manifest['files'].get('render'),
            elapsedSeconds=round(time.monotonic()-started,2),note='单页本地验证；不代表模型生成质量或整套模板已适配。')
        write_json(output,report)
        store.settle(project,job['id'],'run.completed','completed',lease=lease,result=report,expectedToken=sha256(project/'project.json'),stage='本地单页验证已完成',message='原生内容替换、设计保持与交付检查已记录；模型调用为零')
        report['runId']=job['id'];write_json(output,report);return report
    except BaseException as exc:
        store.settle(project,job['id'],'run.failed','failed',lease=lease,error=dict(code='local_validation',hint=str(exc)))
        raise


def page_pixel_fidelity(before,after,boxes,canvas):
    """Report actual pixel changes outside the explicitly edited native text frames."""
    from PIL import Image,ImageChops,ImageDraw
    with Image.open(before) as first,Image.open(after) as last:
        a=first.convert('RGB');b=last.convert('RGB')
        if a.size!=b.size:return dict(status='not_comparable',reason='Office page dimensions differ')
        mask=Image.new('L',a.size,255);draw=ImageDraw.Draw(mask);sx=a.width/canvas[0];sy=a.height/canvas[1]
        for box in boxes:
            draw.rectangle((max(0,int(box['x']*sx)-2),max(0,int(box['y']*sy)-2),min(a.width,int((box['x']+box['w'])*sx)+2),min(a.height,int((box['y']+box['h'])*sy)+2)),fill=0)
        bands=ImageChops.difference(a,b).split();diff=ImageChops.lighter(ImageChops.lighter(bands[0],bands[1]),bands[2])
        outside=ImageChops.multiply(diff,mask);changed=sum(count for value,count in enumerate(outside.histogram()) if value)
        return dict(status='unchanged_outside_edit_regions' if changed==0 else 'needs_visual_review',outsideChangedPixels=changed,
            excludedTextFrames=len(boxes),width=a.width,height=a.height,note='仅排除本次文字框及2px绘制边缘；像素比较不替代视觉判断。')


if __name__=='__main__':main()
