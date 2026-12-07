"""Build project-owned template workspaces and publish their actual PowerPoint previews."""
from pathlib import Path
import json,sys,shutil
from uuid import uuid4
from lxml import etree as E
from PIL import Image,ImageDraw,ImageFont
ARCHIVE=Path(__file__).resolve().parents[1]
ROOT=ARCHIVE.parents[1];sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.runtime import runtime,run,write_json
from pptflow.agent.native_workspace import NativeObject,materialize_objects,apply_template,xml,tag
from pptflow.agent.upstream_studio import export_native
from pptflow.agent.mutation import office_write

PACKS=[
 dict(id='business-review',title='经营判断',description='经营复盘与决策汇报。深海蓝、暖白与铜金，强调指标、差异和下一步。',categories=['经营汇报','工作总结'],
      palette=['#F7F6F2','#FFFFFF','#172B43','#5A6977','#B77526','#416E89','#A3AAB3','#CFD5D9','#EEE9DD','#142A43','#FFFFFF'],heading='Microsoft YaHei',body='Microsoft YaHei',
      cover='季度经营复盘',subtitle='2026年第四季度\n合成经营数据演示',claim='第四季度收入超过目标7万元',lead='87 万元',explanation='第四季度目标为80万元。\n本页仅展示合成数据，\n不代表实际经营结果。',comparison=['实际收入','32 / 51 / 68 / 87 万元','季度目标','40 / 50 / 65 / 80 万元'],process=['核对口径','对比目标','安排复盘'],diagram=['原始收入记录','季度目标','差异分析','下期行动'],narrative=['先解释差异','收入超过目标不等于利润提升。\n成本、回款和客户结构仍需单独核对。'],closing='明确下期经营动作',next='先核对差异来源，再安排负责人和复盘时间。'),
 dict(id='product-proposal',title='产品提案',description='产品发布与方案提案。冷白、钴蓝与亮橙，以大标题、原生示意图和开放分栏展开。',categories=['产品提案','商业计划'],
      palette=['#F3F6FD','#FFFFFF','#17243F','#596880','#315EDD','#E37931','#468D8A','#CAD5EA','#E3EBFC','#142344','#FFFFFF'],heading='DengXian',body='Microsoft YaHei',
      cover='演示协作平台提案',subtitle='把资料整理、制作与修改\n放进同一份文稿',claim='先确定内容，再进入页面设计',lead='内容先行',explanation='资料支持事实。\n大纲组织表达。\n页面负责让重点被看见。',comparison=['资料阅读','保留原始文件与来源，\n明确需要解释的问题。','演示制作','按已保存的大纲生成页面，\n允许逐页调整与精修。'],process=['整理资料','讨论大纲','制作与修改'],diagram=['资料与需求','当前大纲','演示文稿','网页或桌面改稿'],narrative=['让修改有明确目标','框选需要改变的区域，描述希望解决的问题。\n复杂排版可在PowerPoint或WPS中完成后导入。'],closing='先完成一份可讨论的稿件',next='保留事实与来源，用实际页面检验表达是否清楚。'),
 dict(id='research-defense',title='研究答辩',description='研究方案与学术答辩。纸白、墨绿与琥珀，宋体标题配清晰正文，保留方法、证据和研究边界。',categories=['研究答辩','研究方案'],
      palette=['#F6F8F4','#FFFFFF','#193F37','#597167','#287463','#AF782E','#7198A3','#CAD8CF','#E4EDE5','#193E35','#FFFFFF'],heading='SimSun',body='DengXian',
      cover='演示文稿阅读路径研究',subtitle='研究方案示例\n尚未开展正式实验',claim='研究关注读者如何找到页面重点',lead='阅读路径',explanation='比较不同内容层级的呈现方式。\n观察任务完成过程，\n而非只收集外观偏好。',comparison=['研究问题','读者如何识别主张与证据，\n哪些页面需要反复阅读。','研究边界','本样稿用于说明研究结构，\n不提供实验结论。'],process=['提出问题','设计任务','整理观察'],diagram=['页面材料','阅读任务','观察记录','分析与局限'],narrative=['区分假设与结论','清楚说明样本、任务和比较条件。\n证据不足时保留边界，不把设计判断写成实验发现。'],closing='以可检验的问题结束陈述',next='正式研究前确定任务、记录方法和比较条件。'),
 dict(id='editorial-story',title='编辑叙事',description='品牌叙事、文化内容与观点表达。暖纸、陶红与墨黑，大字引题、留白分栏和章节色面。',categories=['编辑叙事','品牌介绍'],
      palette=['#FAF3E8','#FFFCF6','#352C27','#79695D','#AF432B','#47786D','#B68A44','#D9C9B6','#EFE0CC','#302722','#FFFFFF'],heading='SimSun',body='Microsoft YaHei',
      cover='把复杂资料讲清楚',subtitle='一次关于阅读与表达的讨论\n编辑叙事样稿',claim='先告诉读者，这一页在解释什么',lead='一页一问',explanation='标题提出问题或判断。\n图形说明关系。\n细节留给必要的解释。',comparison=['主张','用一句具体的话说明\n这一页希望读者理解什么。','证据','给出能支持主张的材料，\n同时说明条件和边界。'],process=['找到问题','整理关系','选择表达'],diagram=['资料中的细节','读者的问题','页面主张','必要的证据'],narrative=['让留白承担阅读节奏','不用把所有材料压进同一页。\n删去重复的结论，让证据和解释各有位置。'],closing='把重点留在读者记忆里',next='用明确的结论收束，并给出与内容相关的下一步。'),
]
ROLES=[('cover','封面'),('chapter','章节'),('claim','核心主张'),('comparison','双侧对比'),('process','连续流程'),('diagram','关系图解'),('chart','数据图表'),('table','数据明细'),('narrative','观点叙事'),('closing','收束'),('blank','自由构图')]
DEMO=dict(datasetId='template-demo',categories=['Q1','Q2','Q3','Q4'],categoryLabel='季度',series=[dict(name='收入（万元）',values=[32,51,68,87]),dict(name='目标（万元）',values=[40,50,65,80])],unit='万元',period='2026',synthetic=True)


def add(parent,name,**attrs):return E.SubElement(parent,tag(name),{k.replace('_','-'):str(v) for k,v in attrs.items()})
def rect(parent,id,x,y,w,h,color,**attrs):return add(parent,'rect',id=id,x=x,y=y,width=w,height=h,fill=color,**attrs)


def text_slot(root,id,kind,frame,size,color,font,sample,*,weight=400,align='start'):
    x,y,w,h=frame;index=len([e for e in root if e.get('data-pptx-placeholder')])
    face={'SimSun':'simsun.ttc','DengXian':'Deng.ttf'}.get(font,'msyhbd.ttc' if weight>=700 else 'msyh.ttc')
    measure=ImageFont.truetype('C:/Windows/Fonts/'+face,size);lines=[]
    for original in sample.split('\n'):
        line=''
        for character in original:
            if line and measure.getlength(line+character)>w-8:lines.append(line);line=''
            line+=character
        lines.append(line)
    sample='\n'.join(lines)
    assert size+(len(lines)-1)*size*1.45<=h,(id,sample,frame)
    group=add(root,'g',id=id,data_pptx_placeholder=kind,data_pptx_idx=index,data_pptx_bounds=f'{x} {y} {w} {h}')
    text=add(group,'text',id=id+'-carrier',x=x+w/2 if align=='middle' else x,y=y+size,fill=color,font_family=font,font_size=size,font_weight=weight,text_anchor=align,data_pptx_carrier='true')
    for i,line in enumerate(sample.split('\n')):add(text,'tspan',x=x+w/2 if align=='middle' else x,dy=0 if i==0 else size*1.45).text='{{'+id+'-'+str(i)+'}}'
    return {id+'-'+str(i):line for i,line in enumerate(sample.split('\n'))}


def workspace(pack,role):
    if pack['id']=='editorial-story' and role=='narrative':
        from editorial_narrative import workspace as editorial_workspace
        return editorial_workspace(pack,text_slot)
    p=dict(zip(['paper','surface','ink','muted','accent','secondary','tertiary','line','soft','dark','inverse'],pack['palette']));key=pack['id'];editorial=key=='editorial-story';research=key=='research-defense';product=key=='product-proposal';business=key=='business-review'
    dark=role in ('chapter','closing') or (business and role=='cover');paper=p['dark'] if dark else p['paper'];ink=p['inverse'] if dark else p['ink'];muted=p['line'] if dark else p['muted'];margin=96 if research else 80 if product else 72 if editorial else 64
    root=E.Element(tag('svg'),nsmap={None:'http://www.w3.org/2000/svg'},width='1280',height='720',viewBox='0 0 1280 720',lang='zh-CN')
    root.attrib.update({'font-family':pack['body'],'data-pptx-master':key+('-dark' if dark else '-light'),'data-pptx-master-name':pack['title']+('深色' if dark else '浅色'),'data-pptx-layout':role,'data-pptx-layout-name':dict(ROLES)[role]})
    rect(root,'background',0,0,1280,720,paper,data_pptx_layer='master',data_pptx_editable='false')
    def fixed(id,x,y,w,h,color):return rect(root,id,x,y,w,h,color,data_pptx_layer='layout',data_pptx_editable='false')
    def line(id,x1,y1,x2,y2,color,width=1):return add(root,'line',id=id,x1=x1,y1=y1,x2=x2,y2=y2,stroke=color,stroke_width=width,data_pptx_layer='layout',data_pptx_editable='false')
    samples={};font=pack['heading'];body=pack['body'];width=1280-2*margin
    def slot(id,frame,text,size=28,color=None,kind='body',bold=False,align='start'):
        samples.update(text_slot(root,id,kind,frame,size,color or ink,font if size>=40 else body,text,weight=700 if bold else 400,align=align))
    if role=='blank':return root,samples,[]
    if role not in ('cover','chapter','closing'):
        if business:fixed('heading-accent',margin,39,44,5,p['accent'])
        elif product:fixed('edge-mark',32,58,7,76,p['accent'])
        elif research:line('heading-rule',margin,154,1280-margin,154,p['line'])
        else:fixed('editorial-spine',24,55,5,91,p['accent'])
        slot('footer',(margin,668,width,30),'合成数据与结构示例，不代表真实研究或经营结果',15,p['muted'])
    if role=='cover':
        if business:
            fixed('cover-field',886,0,394,720,p['accent']);fixed('cover-inset',920,70,360,580,p['dark']);line('cover-seam',914,90,914,635,p['inverse'],2)
            slot('title',(64,175,770,210),pack['cover'],64,kind='title',bold=True);slot('subtitle',(68,432,720,120),pack['subtitle'],28,p['line'],kind='subtitle')
            slot('cover-number',(964,204,260,180),'Q4',100,p['inverse'],bold=True)
        elif product:
            fixed('product-field',800,0,480,720,p['dark']);fixed('product-edge',800,0,12,720,p['accent'])
            for i in range(3):
                node=add(root,'rect',id=f'plane-{i}',x=866-i*28,y=148+i*103,width=350,height=180,rx=8,fill=p['accent'] if i==1 else p['dark'],stroke=p['inverse'],stroke_width=2,data_pptx_layer='layout',data_pptx_editable='false')
            slot('title',(80,170,660,220),pack['cover'],62,kind='title',bold=True);slot('subtitle',(84,436,630,140),pack['subtitle'],28,p['muted'],kind='subtitle')
        elif research:
            line('cover-top',130,142,1150,142,p['accent'],3);line('cover-bottom',130,582,1150,582,p['line'])
            slot('title',(120,214,1040,180),pack['cover'],60,kind='title',bold=True,align='middle');slot('subtitle',(200,422,880,120),pack['subtitle'],27,p['muted'],kind='subtitle',align='middle')
        else:
            fixed('paper-margin',885,0,395,720,p['accent']);fixed('dark-leaf',938,74,278,570,p['dark']);fixed('paper-leaf',902,128,230,480,p['soft']);line('book-binding',1010,128,1010,610,p['accent'],3)
            slot('title',(72,154,770,220),pack['cover'],66,kind='title',bold=True);slot('subtitle',(78,450,710,130),pack['subtitle'],28,p['muted'],kind='subtitle')
        slot('cover-source',(margin,658,1000,32),'设计样稿，内容与数据仅作演示',16,muted)
    elif role=='chapter':
        if research:line('chapter-rule',margin,168,1184,168,p['accent'],3)
        else:fixed('chapter-side',990 if business else 0,0,290 if business else 20,720,p['accent'])
        slot('chapter-index',(margin,106,350,150),'01',112,p['accent'] if research else p['line'],bold=True)
        slot('title',(margin,320,1000,140),'从问题进入讨论',58,kind='title',bold=True);slot('subtitle',(margin+4,512,990,84),'先说明本次汇报需要回答什么',28,muted,kind='subtitle')
    elif role=='closing':
        if editorial:fixed('closing-end',1118,0,162,720,p['accent'])
        elif product:
            fixed('closing-edge',0,0,22,720,p['secondary']);line('closing-line',margin,524,1180,524,p['accent'],4)
        elif business:fixed('closing-side',1020,0,260,720,p['accent'])
        else:line('closing-rule',margin,522,1184,522,p['secondary'],2)
        slot('title',(margin,185,950,210),pack['closing'],58,kind='title',bold=True);slot('next',(margin+4,440,900,140),pack['next'],28,muted)
    else:
        titles={'claim':pack['claim'],'comparison':'在相同维度上展开比较','process':'把下一步安排为连续行动','diagram':'让输入、判断与行动形成关系','chart':'季度收入与目标对比','table':'保留完整数值和比较口径','narrative':pack['narrative'][0]}
        slot('title',(margin,64,width,110),titles[role],44,kind='title',bold=True)
        if role=='claim':
            if business:fixed('claim-field',820,205,396,400,p['dark']);left=680;right=330;color=p['inverse']
            elif product:line('claim-divider',700,224,700,600,p['accent'],4);left=570;right=400;color=p['ink']
            elif research:line('claim-divider',740,226,740,600,p['line'],2);left=570;right=350;color=p['ink']
            else:fixed('claim-field',margin,208,8,390,p['accent']);left=610;right=370;color=p['ink']
            slot('claim',(margin+14,242,left,240),pack['lead'],72,p['accent'],bold=True);slot('explanation',(850 if business else 790 if research else 746,270,right,290),pack['explanation'],28,color)
        elif role=='comparison':
            gap=64 if research else 48;column=(width-gap)/2;middle=margin+column+gap
            if product:fixed('comparison-accent',middle,196,column,9,p['accent'])
            elif editorial:fixed('comparison-band',middle,195,column,380,p['soft'])
            else:line('comparison-rule',640,214,640,604,p['line'])
            for i in range(2):
                x=margin+i*(column+gap)+(18 if editorial and i else 0)
                slot('label'+str(i+1),(x,218,column-24,80),pack['comparison'][i*2],34,p['accent'],bold=True)
                slot('body'+str(i+1),(x,346,column-34,240),pack['comparison'][i*2+1],28)
        elif role=='process':
            for i,label in enumerate(pack['process']):
                x=margin+i*width/3;w=width/3-38
                line('step-rule'+str(i),x,314,x+w,314,p['line'],2)
                slot('index'+str(i),(x,206,w,95),f'0{i+1}',66,p['accent'],bold=True)
                slot('step'+str(i),(x,352,w,90),label,32,bold=True)
                slot('detail'+str(i),(x,468,w,130),['先说明输入和需要\n解决的问题。','保留适用条件，\n解释关键的关系。','明确下一步如何\n执行与核对。'][i],25,p['muted'])
        elif role=='diagram':
            hubx=480 if research else 460;hubw=320 if research else 360
            fixed('hub-field',hubx,280,hubw,220,p['dark']);line('input-link1',margin+280,286,hubx,326,p['accent'],3);line('input-link2',margin+280,491,hubx,452,p['accent'],3);line('output-link',hubx+hubw,390,970,390,p['accent'],3)
            slot('input1',(margin,234,280,140),pack['diagram'][0],28);slot('input2',(margin,443,280,140),pack['diagram'][1],28)
            slot('hub',(hubx+30,338,hubw-60,120),pack['diagram'][2],32,p['inverse'],bold=True,align='middle');slot('output',(982,339,220,170),pack['diagram'][3],28)
        elif role=='chart':
            chartwidth=730 if research else 770 if product else 730;chartx=margin;insightx=margin+chartwidth+44
            slot('insight',(insightx,248,1280-margin-insightx,305),'数据为合成演示。\n\n收入与目标保持同一\n季度、单位和口径。',26,p['muted'])
            data=(chartx,200,chartwidth,420)
        elif role=='table':
            slot('summary',(margin,184,width,70),'单位：万元，报告期：2026年，合成演示数据',26,p['muted']);data=(margin,274,width,330)
        elif role=='narrative':
            if editorial:fixed('narrative-quote',margin,208,6,380,p['accent'])
            elif product:fixed('narrative-field',margin,214,390,370,p['soft'])
            else:line('narrative-rule',margin+400,218,margin+400,600,p['line'],2)
            slot('lead',(margin+22,252,330,280),{'product-proposal':'让修改\n有明确目标','editorial-story':'让留白承担\n阅读节奏'}.get(key,pack['narrative'][0]),42,p['accent'],bold=True)
            slot('body',(margin+466,270,width-480,300),pack['narrative'][1],28)
    objects=[]
    if role in ('chart','table'):
        x,y,w,h=data;group=add(root,'g',id='data-slot',data_pptx_placeholder=role,data_pptx_idx=20,data_pptx_bounds=f'{x} {y} {w} {h}')
        add(group,'g',id='data-carrier',data_pptx_carrier='true',data_workbench_object='sample-data')
        objects=[NativeObject(id='sample-data',kind=role,dataRef='template-demo',box=dict(x=x,y=y,w=w,h=h),axisTitle='金额（万元）' if role=='chart' else '',majorUnit=20 if role=='chart' else None)]
    return root,samples,objects


@office_write
def main():
    config=runtime();results=[];public=ARCHIVE/'app/web/template-library';work=ROOT/'tmp/template-packs';work.mkdir(parents=True,exist_ok=True);write_json(work/'edits.json',[])
    for pack in PACKS:
        if pack['id']=='editorial-story':
            from editorial_narrative import publish
            publish(work/'editorial-story'/uuid4().hex[:8])
            results.append(dict(id=pack['id'],pages=10,layouts=11,renderer='Microsoft PowerPoint',renderedPages=1))
            continue
        output=ARCHIVE/'app/template-packs'/pack['id'];(output/'templates').mkdir(parents=True,exist_ok=True)
        palette=dict(zip(['paper','surface','ink','muted','accent','secondary','tertiary','line','soft','dark','inverse'],pack['palette']));theme=dict(colors=palette,typography=dict(heading=pack['heading'],body=pack['body']))
        manifest=dict(schemaVersion=1,id=pack['id'],revision=1,title=pack['title'],description=pack['description'],categories=pack['categories'],theme=theme,
            rules=['整稿保持字体角色和主题色，数据对象沿用相同配色。','按内容选择页型，复杂关系可用同主题自由构图。','标题和事实来自当前大纲，样稿内容与示例数据不是本次任务的资料。','保持主张、证据和来源的阅读层级，减少连续重复构图。'],layouts=[],provenance=dict(author='AIPPT project',license='Project-owned',method='Original native SVG workspaces; official PPT-master native exporter',sampleData='Explicitly synthetic'))
        project=work/pack['id']/uuid4().hex[:8];(project/'svg_output').mkdir(parents=True);(project/'notes').mkdir()
        for number,(role,title) in enumerate(ROLES,1):
            root,samples,objects=workspace(pack,role);source=E.tostring(root,encoding='unicode');file='templates/'+role+'.svg';(output/file).write_text(source,encoding='utf-8')
            manifest['layouts'].append(dict(file=file,title=title,role=role))
            if role=='blank':continue
            for token,value in samples.items():
                for node in root.iter():
                    if node.text=='{{'+token+'}}':node.text=value
            svg=materialize_objects(E.tostring(root,encoding='unicode'),objects,[DEMO],project/f'objects-{number}',config,theme=theme)
            svg=apply_template(svg,'workbench/'+pack['id']+'/'+file,source,theme)
            (project/'svg_output'/f'{number:03d}.svg').write_text(svg,encoding='utf-8');(project/'notes'/f'{number:03d}.md').write_text('设计样稿，内容和数据仅作演示。\n数据来源：本项目明确标注的合成示例。',encoding='utf-8')
        write_json(output/'pack.json',manifest)
        deck=export_native(project,config,native=True,theme=theme);destination=public/pack['id'];destination.mkdir(exist_ok=True);shutil.copyfile(deck,destination/'template.pptx')
        images=project/'render';run([config['powershell'],'-NoProfile','-File',ROOT/'app/scripts/render-office.ps1','-InputPptx',deck,'-OutputDir',images,'-PlanFile',work/'edits.json'],timeout=180)
        files=sorted(images.glob('slide-*.png'));assert len(files)==10;slides=[];sheet=Image.new('RGB',(1920,3*310),palette['paper']);draw=ImageDraw.Draw(sheet);label=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',16)
        for index,file in enumerate(files):
            image=Image.open(file).convert('RGB');image.thumbnail((1280,720));name=f'{index+1:02d}.jpg';image.save(destination/name,quality=88,optimize=True)
            slides.append(dict(title=ROLES[index][1],image=f'/template-library/{pack["id"]}/{name}'))
            thumb=image.copy();thumb.thumbnail((464,261));x=(index%4)*480+8;y=(index//4)*310+8;sheet.paste(thumb,(x,y));draw.text((x+4,y+269),f'{index+1:02d}  {ROLES[index][1]}',font=label,fill=palette['ink'])
        sheet.save(destination/'overview.png');write_json(destination/'preview.json',dict(renderer='Microsoft PowerPoint',slides=slides,sourceFile='template.pptx',packRevision=1))
        results.append(dict(id=pack['id'],pages=len(files),layouts=len(manifest['layouts']),renderer='Microsoft PowerPoint'))
    print(json.dumps(dict(status='passed',packs=results),ensure_ascii=False))


if __name__=='__main__':main()
