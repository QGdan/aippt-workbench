"""Curated green/gold adapter: reuse the confirmed cover image and rebuild native page types.

This is not an arbitrary PPTX converter. Private originals and derived assets stay
in .aippt. Publish the manifest only after the actual Office preview is ready.
"""
from pathlib import Path
import argparse,base64,hashlib,json,runpy,shutil,sys
from uuid import uuid4
from lxml import etree as E
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.runtime import runtime,write_json,run
from pptflow.agent.upstream_studio import export_native
from pptflow.agent.mutation import office_write


@office_write
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',required=True);parser.add_argument('--publish',action='store_true');parser.add_argument('--revision',type=int,default=1);args=parser.parse_args()
    if args.revision<1:parser.error('--revision must be positive')
    from pptx import Presentation
    source=Path(args.source).resolve();deck=Presentation(source)
    picture=next(s for s in deck.slides[0].shapes if s.shape_type==13)
    image=picture.image;uri='data:'+image.content_type+';base64,'+base64.b64encode(image.blob).decode()
    banner=next(s for s in deck.slides[3].shapes if s.shape_type==13).image
    banner_uri='data:'+banner.content_type+';base64,'+base64.b64encode(banner.blob).decode()
    key='green-gold-report';title='向新汇报 · 绿金（私有适配）'
    base=ROOT/'.aippt/template-adaptation/green-gold';work=base/'adapted';(work/'svg_output').mkdir(parents=True,exist_ok=True);(work/'notes').mkdir(exist_ok=True)
    candidate=base/'pack-candidate';(candidate/'templates').mkdir(parents=True,exist_ok=True)
    helper=runpy.run_path(str(ROOT/'workflow/build-template-packs.py'));slot=helper['text_slot'];add=helper['add'];rect=helper['rect']
    colors=dict(paper='#F7F8F5',surface='#FFFFFF',ink='#183E36',muted='#526B62',accent='#326D5F',secondary='#B68B40',tertiary='#8BAA91',line='#CBD7CD',soft='#E7EEE8',dark='#173E35',inverse='#FFFFFF')
    theme=dict(colors=colors,typography=dict(heading='DengXian',body='Microsoft YaHei'))
    roles=[('cover','照片封面'),('chapter','视觉章节'),('banner','横幅与三组要点'),('comparison','开放双栏'),('process','分阶段行动'),('diagram','关系表达'),('metric','数字与解释'),('closing','照片收束'),('blank','同主题自由构图')]
    manifest=dict(schemaVersion=1,id=key,revision=1,title=title,description='复用用户原模板的绿金道路背景，重构照片封面、视觉章节、横幅图文、关系图和数字表达。文字与图形为原生对象，背景照片为图片。',categories=['工作汇报','工作总结','方案沟通'],theme=theme,layouts=[],rules=['原模板图片为视觉素材，示例文字不是任务事实。','照片封面与章节页使用米金大字，正文保持白底、墨绿文字和少量金色标记。','横幅页承载具体要点，关系页表达实际关系，数字页必须有真实数据依据；不要连续复用相同构图。','保留源文件名与真实定位，纯文字材料不用虚构页码。','这是原图素材复用及原生页型重构，不是原25页无损转换；不恢复动画。'],provenance=dict(method='Curated source-image reuse and native layout reconstruction',sourceSha256=hashlib.sha256(source.read_bytes()).hexdigest(),sourceSlides=len(deck.slides),rights='User-provided private reference; original rights unchanged',originalUnmodified=True))
    manifest['revision']=args.revision
    samples_by_role=[]
    for number,(role,label) in enumerate(roles,1):
        dark=role in ('cover','chapter','closing');r=E.Element('{http://www.w3.org/2000/svg}svg',nsmap={None:'http://www.w3.org/2000/svg'},width='1280',height='720',viewBox='0 0 1280 720',lang='zh-CN')
        r.attrib.update({'font-family':theme['typography']['body'],'data-pptx-master':key+('-photo' if dark else '-paper'),'data-pptx-master-name':title+('照片' if dark else '正文'),'data-pptx-layout':role,'data-pptx-layout-name':label})
        rect(r,'background',0,0,1280,720,colors['dark'] if dark else colors['paper'],data_pptx_layer='master',data_pptx_editable='false')
        if dark:
            add(r,'image',id='source-photo',x=0,y=0,width=1280,height=720,href=uri,data_pptx_layer='master',data_pptx_editable='false')
            rect(r,'reading-field',54,112,610,476,colors['dark'],data_pptx_layer='layout',data_pptx_editable='false')
            rect(r,'gold-rule',88,153,84,5,colors['secondary'],data_pptx_layer='layout',data_pptx_editable='false')
            rect(r,'footer-field',54,657,1172,45,colors['dark'],data_pptx_layer='layout',data_pptx_editable='false')
        elif role!='blank':
            rect(r,'heading-band',0,0,1280,142,colors['dark'],data_pptx_layer='layout',data_pptx_editable='false')
            rect(r,'gold-mark',72,126,86,4,colors['secondary'],data_pptx_layer='layout',data_pptx_editable='false')
        samples={}
        def text(id,box,value,size=28,color=None,kind='body',bold=False):
            samples.update(slot(r,id,kind,box,size,color or colors['ink'],theme['typography']['heading'] if kind=='title' else theme['typography']['body'],value,weight=700 if bold else 400))
        if role!='blank':
            text('footer',(72,674,1136,28),'设计样稿，内容仅为表达示例',14,'#FFFFFF' if dark else colors['muted'])
        if dark:
            text('title',(88,206,536,210),{'cover':'向新出发\n年度工作回顾','chapter':'01\n先理清要回答的问题','closing':'把讨论转化为\n下一步行动'}[role],54,'#F1DEAB',kind='title',bold=True)
            text('subtitle',(90,465,520,88),'明确依据，讲清重点\n示例内容，不代表实际成果',25,'#FFFFFF')
        elif role!='blank':
            text('title',(72,36,1136,86),label+'：用合适的结构讲清内容',40,'#FFFFFF',kind='title',bold=True)
            if role=='banner':
                add(r,'image',id='source-banner',x=72,y=170,width=1136,height=231,href=banner_uri,data_pptx_layer='layout',data_pptx_editable='false')
                for i in range(3):
                    x=72+i*388;rect(r,'card-'+str(i),x,426,360,210,colors['soft'],data_pptx_layer='layout',data_pptx_editable='false')
                    text('heading'+str(i),(x+22,446,316,66),['已有依据','需要讨论','下一步安排'][i],30,bold=True)
                    text('body'+str(i),(x+22,536,316,90),'保留具体说明\n不预设未提供的结论',24)
            elif role=='comparison':
                for i in range(2):
                    x=72+i*600;rect(r,'label-mark'+str(i),x,204,70,4,colors['secondary'],data_pptx_layer='layout',data_pptx_editable='false')
                    text('heading'+str(i),(x,232,530,85),['已经知道什么','还需要补充什么'][i],38,bold=True)
                    text('body'+str(i),(x,355,518,250),'用来源支持当前判断\n区分事实与建议\n说明适用条件',29)
            elif role=='process':
                for i in range(3):
                    x=72+i*388;rect(r,'step-rule'+str(i),x,308,338,3,colors['secondary'],data_pptx_layer='layout',data_pptx_editable='false')
                    text('index'+str(i),(x,202,320,95),f'0{i+1}',65,colors['accent'],bold=True)
                    text('step'+str(i),(x,350,338,100),['理解问题','核对依据','安排下一步'][i],33,bold=True)
                    text('detail'+str(i),(x,492,338,130),'明确输入与产出\n尚待确定的内容应标明',25,colors['muted'])
            elif role=='diagram':
                rect(r,'hub-plane',472,264,336,230,colors['dark'],data_pptx_layer='layout',data_pptx_editable='false')
                for id,x1,y1,x2,y2 in [('in-a',345,268,472,320),('in-b',345,526,472,438),('out',808,378,953,378)]:add(r,'line',id=id,x1=x1,y1=y1,x2=x2,y2=y2,stroke=colors['secondary'],stroke_width=3,data_pptx_layer='layout',data_pptx_editable='false')
                text('input1',(72,226,275,135),'资料与事实',31);text('input2',(72,471,275,135),'读者的问题',31)
                text('hub',(500,326,278,120),'形成判断',38,'#FFFFFF',bold=True);text('output',(965,327,243,160),'讨论与行动',31)
            elif role=='metric':
                text('metric',(72,218,505,170),'73 万元',84,colors['accent'],bold=True)
                text('metric-label',(76,430,500,160),'数字表达示例\n本页数字为合成样例',29,colors['muted'])
                rect(r,'evidence-mark',665,220,5,360,colors['secondary'],data_pptx_layer='layout',data_pptx_editable='false')
                text('interpretation',(708,240,490,118),'先交代口径\n再解释数字的意义',36,bold=True)
                text('evidence',(708,424,490,178),'保留单位、时间与来源\n缺少明细时不绘制比例',28)
        # Master/layout layers precede filled slide carriers in the native contract.
        r[:]=sorted(r,key=lambda n:{'master':0,'layout':1}.get(n.get('data-pptx-layer'),2))
        name='templates/'+role+'.svg';(candidate/name).write_text(E.tostring(r,encoding='unicode'),encoding='utf-8');manifest['layouts'].append(dict(file=name,title=label,role=role))
        if role=='blank':continue
        for n in r.iter():
            if n.text and n.text.startswith('{{'):n.text=samples[n.text[2:-2]]
        (work/'svg_output'/f'{number:03d}.svg').write_text(E.tostring(r,encoding='unicode'),encoding='utf-8');(work/'notes'/f'{number:03d}.md').write_text('设计样稿；图片来自用户提供的私有模板，文字与数字为合成演示。',encoding='utf-8');samples_by_role.append(label)
    config=runtime();write_json(work/'edits.json',[]);pptx=export_native(work,config,native=True,theme=theme)
    # Render through the existing Office worker without importing user content into a project.
    render=work/('render-'+uuid4().hex[:8])
    command=[config['powershell'],'-NoProfile','-File',str(ROOT/'app/scripts/render-office.ps1'),'-InputPptx',str(pptx),'-OutputDir',str(render),'-PlanFile',str(work/'edits.json')]
    result=run(command,timeout=180);(work/'render-command.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    write_json(candidate/'pack.pending.json',manifest)
    write_json(work/'last-render.json',dict(directory=str(render),pptxSha256=hashlib.sha256(pptx.read_bytes()).hexdigest()))
    if args.publish:
        from pptflow.template_library import PRIVATE_PACKS
        destination=PRIVATE_PACKS/key;public=destination/'public';public.mkdir(parents=True,exist_ok=True)
        shutil.copytree(candidate/'templates',destination/'templates',dirs_exist_ok=True);shutil.copyfile(pptx,public/'template.pptx')
        files=sorted(render.glob('slide-*.png'));assert len(files)==len(samples_by_role)
        sheet=Image.new('RGB',(1920,620),'#F7F8F5');draw=ImageDraw.Draw(sheet);font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',20);slides=[]
        for i,file in enumerate(files):
            with Image.open(file) as image:
                image=image.convert('RGB');image.thumbnail((1280,720));name=f'{i+1:02d}.jpg';image.save(public/name,quality=88)
                image.thumbnail((464,261));x=8+(i%4)*480;y=8+(i//4)*310;sheet.paste(image,(x,y));draw.text((x,y+267),samples_by_role[i],font=font,fill=colors['ink'])
            slides.append(dict(title=samples_by_role[i],image=f'/template-library/{key}/{name}'))
        sheet.save(public/'overview.png');write_json(public/'preview.json',dict(renderer='Microsoft PowerPoint',slides=slides,sourceFile='template.pptx',packRevision=args.revision))
        write_json(destination/'pack.json',manifest)
    print(json.dumps(dict(status='published' if args.publish else 'authored',workspace=str(work),pptx=str(pptx),candidate=str(candidate),roles=samples_by_role,render=str(render)),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
