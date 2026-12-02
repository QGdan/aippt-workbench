"""Editable page compositions. A style changes roles, not the source's meaning."""
from copy import deepcopy
from .runtime import APP,read_json

STYLES={
    'cobalt':dict(title='钴蓝 · 科技提案',description='深海蓝、亮钴蓝与暖橙，适合产品、技术和方案汇报。',colors=dict(paper='F3F5FA',white='FFFFFF',ink='16243C',muted='53637B',accent='275DDB',gold='C35C25',line='CAD4E5',soft='E0E8F8',dark='12223F',pale='C8D7F3')),
    'clay':dict(title='陶土 · 编辑叙事',description='暖白、陶土红与墨黑，适合品牌、研究叙事和人文主题。',colors=dict(paper='F7F2E9',white='FFFDFA',ink='302B28',muted='71645C',accent='B4462E',gold='386B69',line='DACFC0',soft='EEE0D0',dark='302B28',pale='E8D5BF')),
    'forest':dict(title='青绿 · 专业研究',description='冷白、墨绿与琥珀，适合医疗、研究和公共服务。',colors=dict(paper='F1F5F3',white='FFFFFF',ink='173B36',muted='4E6963',accent='157C6E',gold='A66317',line='CADCD5',soft='DDECE6',dark='163D36',pale='C1DCD2')),
}
TYPE_PAIRS={'modern':('DengXian','Microsoft YaHei'),'editorial':('SimHei','DengXian'),'technical':('Microsoft YaHei','DengXian')}


def box(x,y,w,h):return dict(x=x,y=y,w=w,h=h)
def slot(x,y,w,h,style,chars=100,lines=4,types=None):
    return dict(boxPt=box(x,y,w,h),types=types or ['text'],defaults=dict(style=style) if not types else {},capacity=dict(maxChars=chars,maxLines=lines) if not types else {})
def shape(id,x,y,w,h,fill,kind='rect',line=None):return dict(id=id,type='shape',shape=kind,fill=fill,line=line,boxPt=box(x,y,w,h))
def text(id,value,x,y,w,h,style):return dict(id=id,type='text',text=value,style=style,boxPt=box(x,y,w,h))


def resources(style='cobalt',type_pair='modern'):
    palette=STYLES[style];heading,body=TYPE_PAIRS[type_pair]
    theme=read_json(APP/'themes/research-editorial.json');theme.update(themeId='studio-'+style,revision=1,fontFamily=body,colors=deepcopy(palette['colors']))
    def typ(size,color='ink',bold=False,font=None,align='left'):return dict(fontSize=size,color=color,bold=bold,align=align,**(dict(fontFamily=font) if font else {}))
    theme['textStyles'].update(
        heading=typ(32,bold=True,font=heading),title=typ(43,'white',True,heading),body=typ(19),muted=typ(12,'muted'),small=typ(10.5,'muted'),
        whiteSmall=typ(10.5,'pale'),whiteLabel=typ(12,'pale',True),whiteBody=typ(20,'white'),whiteTitle=typ(36,'white',True,heading),
        lead=typ(29,bold=True,font=heading),subheading=typ(22,bold=True,font=heading),eyebrow=typ(12,'accent',True),
        accentTitle=typ(24,'accent',True,heading),display=typ(76,'accent',True,'Bahnschrift'),displaySoft=typ(112,'soft',True,'Bahnschrift'),
        step=typ(42,'accent',True,'Bahnschrift'),node=typ(18,'ink',True,heading,'center'),hub=typ(23,'white',True,heading,'center'),
        inverseDisplay=typ(44,'white',True,heading),inverseLead=typ(27,'white',True,heading),annotation=typ(14,'muted'),
    )
    layouts={}
    def page(name,description,role='section',background='paper',elements=None,slots=None,inverse=False):
        shared=dict(headline=slot(48,70,864,98,'whiteTitle' if inverse else 'heading',58,2),label=slot(48,29,790,22,'whiteLabel' if inverse else 'eyebrow',40,1),footer=slot(48,496,760,32,'whiteSmall' if inverse else 'small',100,2),page=slot(840,502,72,20,'whiteSmall' if inverse else 'small',12,1))
        shared.update(slots or {});layouts[name]=dict(description=description,role=role,background=background,elements=elements or [],slots=shared)
    page('cover-signal','封面：左侧强标题、右侧信号场，适合项目名称和核心定位。','cover','dark',
        [shape('field',696,0,264,540,'accent'),shape('signal',750,114,156,156,'gold','ellipse'),shape('cut',750,192,156,78,'dark'),shape('rule',50,315,80,5,'gold')],
        dict(headline=slot(50,112,610,185,'title',64,3),subtitle=slot(50,346,590,90,'whiteBody',100,3),domain=slot(728,332,190,100,'whiteBody',30,3)),True)
    page('statement','转折或主张页：一条明确判断与一句解释，留白不是缺内容。','section','dark',
        [shape('edge',0,0,14,540,'gold'),shape('underline',50,366,100,5,'accent')],
        dict(headline=slot(50,116,850,180,'inverseDisplay',60,3),takeaway=slot(50,399,780,68,'whiteBody',76,2)),True)
    page('split-editorial','论证：左侧主张、右侧解释，适合因果、背景与边界；不是并列清单。',elements=[shape('spine',485,195,2,270,'line')],
        slots=dict(lead=slot(50,202,390,220,'lead',66,5),body=slot(530,205,370,246,'body',185,9)))
    page('comparison','真正对比：左右使用相同维度，保留条件与限制。','comparison',elements=[shape('left-field',48,190,420,278,'white'),shape('right-field',492,190,420,278,'soft'),shape('accent-rule',492,190,420,5,'accent')],
        slots=dict(leftTitle=slot(72,212,368,42,'subheading',24,1),leftBody=slot(72,272,368,166,'body',112,6),rightTitle=slot(516,212,368,42,'accentTitle',24,1),rightBody=slot(516,272,368,166,'body',112,6)))
    page('process','顺序或阶段：三步连续路径，只有资料支持顺序才使用箭头。','method',elements=[shape('path',94,259,770,3,'line'),shape('arrow1',320,242,32,34,'accent','chevron'),shape('arrow2',620,242,32,34,'accent','chevron')]+[text('index'+str(i+1),f'0{i+1}',60+i*300,188,180,56,'step') for i in range(3)],
        slots={k:v for i in range(3) for k,v in [(f'title{i+1}',slot(60+i*300,284,240,48,'subheading',24,2)),(f'body{i+1}',slot(60+i*300,346,240,106,'body',66,5))]})
    page('timeline','四个时点或里程碑；保持真实时间，不把并列能力画成时间线。','method',elements=[shape('spine',90,265,780,3,'line')]+[shape('point'+str(i),88+i*246,254,24,24,'accent' if i%2==0 else 'gold','ellipse') for i in range(4)],
        slots={k:v for i in range(4) for k,v in [(f'when{i+1}',slot(54+i*225,196,210,45,'accentTitle',18,1)),(f'event{i+1}',slot(54+i*225,306,195,133,'body',66,6))]})
    page('architecture','中心组件与输入输出：几何表达真实关系，避免无依据中心化。','method',elements=[shape('hub-field',370,220,220,190,'accent','roundRect'),shape('left-arrow',300,300,46,40,'gold','rightArrow'),shape('right-arrow',614,300,46,40,'gold','rightArrow'),shape('input-rule',55,320,235,2,'line'),shape('output-rule',672,320,235,2,'line')],
        slots=dict(hub=slot(390,244,180,140,'hub',32,4),input1=slot(55,212,235,94,'body',56,4),input2=slot(55,346,235,94,'body',56,4),output1=slot(672,212,235,94,'body',56,4),output2=slot(672,346,235,94,'body',56,4)))
    page('number-focus','有来源的关键数字：一个数字与其口径、解释；禁止填虚构百分比。','results',elements=[shape('side',655,188,257,281,'dark')],
        slots=dict(value=slot(55,190,550,112,'display',16,1),context=slot(55,320,540,108,'lead',64,3),interpretation=slot(680,212,205,215,'whiteBody',100,8)))
    page('evidence-chart','数据证据：左侧原生图表、右侧结论；必须有真实已登记dataRef。','results',elements=[shape('insight-field',658,190,254,280,'soft')],
        slots=dict(chart=slot(48,190,580,280,'body',types=['chart']),insight=slot(682,215,206,225,'body',110,8)))
    page('table-analysis','二维事实或方案比较：原生可编辑表格与摘要；非表格内容不强行表格化。','comparison',
        slots=dict(summary=slot(50,184,860,45,'subheading',52,1),table=slot(50,252,860,215,'body',types=['table'])))
    page('photo-story','图文：左侧真实已登记图片、右侧主张解释；无合适图片时换其他构图。',
        slots=dict(image=slot(48,190,450,280,'body',types=['image']),lead=slot(544,192,360,95,'lead',44,3),body=slot(544,312,360,150,'body',108,6)))
    page('four-principles','四个并列原则、任务或边界；没有关系则不加箭头。','summary',elements=[shape('vertical',478,190,2,280,'line'),shape('horizontal',48,324,864,2,'line')],
        slots={k:v for i in range(4) for k,v in [(f'title{i+1}',slot(62+(i%2)*450,192+(i//2)*144,385,42,'accentTitle',30,1)),(f'body{i+1}',slot(62+(i%2)*450,241+(i//2)*144,385,64,'body',64,3))]})
    page('closing','收束：核心结论与明确下一步；用大尺度色域结束而非重复文字清单。','summary','dark',
        [shape('closing-field',666,0,294,540,'accent'),shape('closing-mark',744,58,135,135,'gold','ellipse')],
        dict(headline=slot(50,112,574,170,'title',60,3),nextStep=slot(50,330,565,105,'whiteBody',110,4),commitment=slot(710,282,198,170,'inverseLead',46,5)),True)
    page('freeform','自由原生编排：复杂分支、层级或独特论证不适合预设时，使用slots.body={type:native,background:paper或dark,elements:[原生对象]}，保留标题和页脚。')
    catalog=dict(schemaVersion=1,footnotePolicy='compact',catalogId='studio-'+style,revision=1,themeRef=theme['themeId']+'@1',canvas=dict(widthPt=960,heightPt=540),overflowPolicy='rewrite-or-split',layouts=layouts)
    return theme,catalog


def summary():
    return [dict(id=key,title=value['title'],description=value['description'],colors=list(value['colors'][c] for c in ('dark','accent','gold','paper')),layouts=len(resources(key)[1]['layouts'])-1,freeform=True) for key,value in STYLES.items()]
