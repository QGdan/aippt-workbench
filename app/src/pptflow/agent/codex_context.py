"""Bounded, lossless reads for CLI tool-output limits; no silent truncation."""
import json
from copy import deepcopy
from hashlib import sha256
import re

CONTEXT_BYTES=4000
SVG_TEMPLATE_CONTEXT_VERSION=2


def contrast_ratio(foreground,background):
    """WCAG sRGB relative-luminance contrast for opaque six-digit HEX colors."""
    def luminance(color):
        if not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color):
            raise ValueError('Expected opaque #RRGGBB color')
        rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
        return sum(weight*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
                   for weight,v in zip((.2126,.7152,.0722),rgb))
    a,b=luminance(foreground),luminance(background)
    return (max(a,b)+.05)/(min(a,b)+.05)


def palette_profiles():
    """Original role palettes shared by discovery and new template-free tasks."""
    rows=[
        ('slate-blue','石墨蓝','产品、技术、研究、经营汇报；中性底与一个蓝色焦点。',
         ('#F7F8FA','#FFFFFF','#E9EDF2','#17212F','#1D2939','#526173','#245D99','#707C8B','#805A13','#625381','#FFFFFF')),
        ('pine-teal','松青','医疗、生态、公共服务；以青色强调结论，状态另用语义角色。',
         ('#F5F8F6','#FFFFFF','#E7EEE9','#162D28','#203A32','#4C665C','#126C59','#6E7F75','#76518A','#805A13','#FFFFFF')),
        ('warm-clay','暖陶','人文、品牌、文化与编辑叙事；暖纸底、深墨字与克制陶色。',
         ('#FAF6F0','#FFFFFF','#EEE6DB','#302925','#302925','#6A5B50','#A13E2B','#867365','#266D77','#625381','#FFFFFF')),
        ('night-blue','夜蓝','明确要求深色背景的展示；浅色前景配深底，强调底上用深色字。',
         ('#161A21','#222832','#2D3541','#0C1016','#F5F7FA','#BEC7D2','#8DBBFF','#8A97A8','#F0BE70','#C4ACED','#142238')),
    ]
    profiles=[]
    for id,title,guidance,values in rows:
        roles=dict(zip(('paper','surface','soft','dark','ink','muted','accent','line','secondary','tertiary','inverse'),values))
        roles.update(dict(zip(('success','warning','danger','info'),
            ('#89D2AE','#F0BE70','#FFABB5','#8DBBFF') if id=='night-blue' else ('#226444','#805500','#A52A36','#215A9A'))))
        for role in ('paper','surface','soft','dark','accent'):
            roles['on'+role.title()]=max((roles['ink'],roles['inverse']),key=lambda color:contrast_ratio(color,roles[role]))
        profiles.append(dict(id=id,title=title,roles=roles,guidance=guidance))
    return profiles


def _palette_contrast(roles):
    checks=[]
    for background in ('paper','surface','soft','dark','accent'):
        foreground='on'+background.title()
        if foreground in roles and background in roles:
            ratio=contrast_ratio(roles[foreground],roles[background])
            checks.append(dict(foreground=foreground,background=background,ratio=round(ratio,3),minimum=4.5,passes=ratio>=4.5))
    for background in ('paper','surface','soft'):
        for foreground in ('ink','muted','success','warning','danger','info','accent','secondary','tertiary'):
            if foreground not in roles or background not in roles:continue
            minimum=3 if foreground in ('accent','secondary','tertiary') else 4.5
            ratio=contrast_ratio(roles[foreground],roles[background])
            checks.append(dict(foreground=foreground,background=background,ratio=round(ratio,3),minimum=minimum,passes=ratio>=minimum))
    return checks


def _select_palette(content,preference):
    # Only task intent/brief enters here; source documents and page evidence cannot choose the theme.
    text=(content if isinstance(content,str) else json.dumps(content,ensure_ascii=False)).casefold()
    choices=[('night-blue',('深色背景','深色主题','暗色背景','夜蓝','dark background','dark theme','night-blue')),
             ('slate-blue',('蓝色','石墨蓝','slate-blue')),
             ('pine-teal',('青色','绿色','松青','pine-teal')),
             ('warm-clay',('陶土','暖陶','warm-clay'))]
    for id,words in choices:
        if any(word in text for word in words):return id,'任务明确指定色彩方向：'+id
    topics=[('pine-teal',('医疗','健康','生态','环保','公共服务','health','medical','ecology')),
            ('warm-clay',('人文','文化','艺术','品牌叙事','heritage','culture','arts'))]
    for id,words in topics:
        if any(re.search(r'\b'+word+r'\b',text) if word.isascii() else word in text for word in words):
            return id,'任务主题适用：'+id
    id='warm-clay' if preference=='editorial' else 'slate-blue'
    return id,'编辑叙事使用暖纸陶色' if preference=='editorial' else '未指定色彩时使用中性纸底与单蓝色焦点'


def _palette_policy(packs,preference,content):
    policy=dict(mode='template' if packs else 'local-profile',
        thresholds=dict(normalText=4.5,largeText=3,meaningfulGraphics=3),
        colorBlindSafety=dict(statusRequires=['text-label','symbol'],seriesRequires=['direct-label','dash-or-marker-or-pattern'],
            validation='author-must-apply-redundant-encoding; contrast-is-not-a-color-vision-test'),
        rules=[
            '底色使用 paper/surface/soft 分层，文字使用对应 onPaper/onSurface/onSoft；dark 与 accent 底各配 onDark/onAccent，不默认配白字。',
            '全稿保持一个装饰强调色 accent；secondary/tertiary 仅用于确有不同系列的数据，不轮换为章节装饰色。',
            'ink 用于正文，muted 用于说明；普通字至少 4.5:1，大字（18pt 常规或14pt 加粗）至少 3:1，有意义图形对背景至少 3:1；低于阈值改用合格前景或实色衬底。',
            'success/warning/danger/info 只表示真实状态，不作装饰；状态同时写明文字并配符号，不能仅靠红绿区分。',
            '图表系列使用直接标签，并用不同线型、标记或纹理冗余编码；灰度下仍能识别。色差及对比值不等于已通过色盲模拟或实际投影验收。',
            '照片与渐变上先加不透明文字衬底再按衬底计算；透明混色不可沿用此处不透明 HEX 的对比值。',
        ])
    if packs:
        policy['selection']='按最终 templateId 使用该包原色；无主题先读原页，不套本地方案；低对比只调整新增对象，不重染原版。'
    else:
        id,reason=_select_palette(content,preference)
        profile=next(p for p in palette_profiles() if p['id']==id)
        policy.update(profile=profile,selection=reason,contrastChecks=_palette_contrast(profile['roles']))
    return policy


def composition_styles():
    """One source for the first-draft chooser and its frozen task principles."""
    return [
        dict(id='auto',title='自动',description='结合模板、素材与内容自主选择，保留原色。',rules=[
            '先看原页、真实素材与内容关系；原版相符时沿用其网格、字体层级与对象角色。',
            '独立对象按内容择法：有合适主视觉且需要叙事时用编辑叙事；同维比较、数据或高密度证据用瑞士网格；复杂关系以实际角色与路径为先。',
            '没有合适图片不强造主视觉；在每页设计说明中写明选择依据，制作后看实际页图判断是否相得益彰。']),
        dict(id='template',title='模板原色',description='沿用所选模板的网格、字级与色彩角色。',rules=[
            '自由构图先参考所选模板的对齐线、间距和字级；保留原色，新增对象继承相应角色。',
            '内容或素材不适合原页时另做同主题独立构图，不挤占装饰或伪造占位符。']),
        dict(id='editorial',title='编辑叙事',description='主视觉、非对称标题与留白，组织一条叙事。',rules=[
            '自由构图围绕一个内容主张与合适的真实主视觉，使用非对称分栏、裁切和大尺度标题形成阅读顺序。',
            '证据与注释从属于主张；无合适图片时用文字主张与留白，不堆等宽卡片，不更换模板原色。']),
        dict(id='swiss',title='瑞士网格',description='对齐网格、清晰字级与可比较的证据。',rules=[
            '自由构图用一致列网格、基线和间距组织文字、数据与图片，以字级和对齐建立阅读顺序。',
            '同维证据对齐比较；局部焦点使用模板强调色，以细线和留白分组，不把所有信息套进装饰卡片。']),
    ]


def freeze_first_draft_style(packs,preference='auto',*,content='',audience_notes=False):
    """Project wording and theme roles for new/free native objects, frozen per task."""
    templates=[]
    for pack in packs:
        theme=pack.get('theme') or {}
        palette=theme.get('colors') or theme.get('palette') or {}
        colors={k:v for k,v in palette.items() if isinstance(v,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',v)}
        surfaces={}
        for role in ('paper','surface','soft','dark','accent'):
            if role not in colors:continue
            candidates=[k for k in ('ink','inverse','dark','muted') if k in colors and colors[k].lower()!=colors[role].lower()]
            if not candidates:continue
            foreground=max(candidates,key=lambda k:contrast_ratio(colors[role],colors[k]))
            surfaces[role]=dict(background=colors[role],onSurface=colors[foreground],onSurfaceToken=foreground)
        templates.append(dict(templateId=pack['id'],revision=pack['revision'],resourceHash=pack.get('resourceHash'),
            originalTemplate=pack.get('mode')=='native-pptx',palette=deepcopy(palette),typography=deepcopy(theme.get('typography') or {}),
            roles=dict(surfaces=surfaces,**{k:colors[k] for k in ('ink','muted','line','accent') if k in colors}),
            contrastChecks=_palette_contrast(dict(colors,**{'on'+role.title():pair['onSurface'] for role,pair in surfaces.items()}))))
    composition=next((value for value in composition_styles() if value['id']==preference),None)
    if composition is None:raise ValueError('Unknown first-draft composition preference: '+str(preference))
    frozen = dict(revision=5,scope='new-or-free-native-objects',composition=composition,
        designGuidance=(
            'Check savedDesign in the ppt_context overview. If false, read the outline, sources and visualStyle, '
            'then call ppt_save_design before requesting ppt_context(method=savedDesign). '
            'If true, reuse the saved design. Keep photo credit and essential qualifications on the page. '
            'Put repeated caveats and background in speaker notes unless explicitly required on the slide. '
            'Each observation should add a visible detail beyond its heading.'),
        palettePolicy=_palette_policy(packs,preference,content),
        originalPolicy='所有偏好只约束新增或独立自由对象；原版页沿用其网格、角色、字体、色彩与图层，按适配合同填充，不重排原版。手选为可选偏好，仍须审核内容与素材是否相符，并在已保存设计 rationale 中说明取舍。',
        rules=[
            '仅建议新增或自由原生对象；原版页优先沿用该页字体、色彩、图层与占位符，不整稿重染。',
            '标题说清本页主张，正文提供可观察的证据。图片旁保留出处，页上用短句保留影响理解的事实限定。详细使用背景、非背书说明和重复限定放入讲稿；原材料要求展示的署名与限定须完整保留。',
            '有模板按当前所选 templateId 读取 palette 与 typography；多包候选各用各的，缺主题先读原页。无模板采用 palettePolicy.profile 的实际 HEX 与角色，整稿保持一致。',
            '新增底色与文字成对使用模板 surfaces 的 background/onSurface 或本地方案的同名 on 角色；强调色只作局部焦点，勿默认配白字。',
            '用 ink、muted、line 区分正文、次级说明与分隔；中性底承载信息，不把每段都铺强调色。',
            '标题与正文沿用原版或主题的 heading/body 字体。独立 SVG 的多行标题按最长一行（含标点）的实际字宽留框，先用可用栏宽，再决定断行。',
            '杂志式构图先选一个主视觉，以裁切、标题与留白组织证据，不叠多个同等抢眼的中心。',
            '瑞士式构图以对齐网格和字级建立秩序，新增对象通常只用一个强调色；不强套到其他页型。',
        ],templates=templates,
        missingTheme='缺失的颜色或字体角色保持未指定；制作前读取所用原页或已保存设计，再决定新增对象的局部样式。')
    if audience_notes:
        frozen['revision'] = 6
        frozen['designGuidance'] = (
            'Check savedDesign before reading it. When absent, read outline, assets and visualStyle, '
            'then call ppt_save_design before requesting savedDesign. On slides show only substantive content. '
            'Keep dates, units and material distinctions such as planned versus actual accurate. '
            'Put credits, source links and IDs, warnings, tips, disclaimers and production details only in '
            'speaker notes. Use speakerNotesAppend for missing notes. Do not reserve a footer for them.')
        frozen['rules'][1] = '页面只展示主题内容。来源、署名、提示、警告、免责声明和制作说明写进对应页讲稿。保留事实含义，预测、计划和实际结果不能混淆。'
    return frozen



def template_content_area(path,svg):
    from .native_workspace import template_contract
    slots=template_contract(path,svg)['slots']
    return dict(slots=[dict(id=slot['id'],kind=slot['type'],bounds=slot['bounds'],carrier=slot['carrierTag']) for slot in slots],
        imageSlots=[slot['id'] for slot in slots if slot['type'] in ('picture','image') and slot['carrierTag']=='image'])


def frozen_svg_templates(packs,content_summary=False):
    return dict(templates=[dict(id=p['id'],revision=p['revision'],resourceHash=p.get('resourceHash'),rules=p.get('rules',[]),
        layouts=[dict(path=l['path'],title=l.get('title'),role=l.get('role'),
            **({'contentArea':template_content_area(l['path'],l['svg'])} if content_summary else {})) for l in p.get('layouts',[])])
        for p in packs if p.get('mode')!='native-pptx'],
        readLayout=dict(templatePath='Exact path from this frozen catalog',offset=0),
        guide='Read templatePath with every nextOffset for the complete frozen SVG and actual templateContract slots. sourceSlide is only for adapted native-pptx originals, never an SVG layout number.'+
            (' contentArea bounds use SVG 1280x720 units; only declared slots are content areas, not guaranteed free space. imageSlots require an explicit picture/image placeholder and image carrier; backgrounds and SVG artwork are not photo slots. Compare actual asset ratio, crop and text space; if unsuitable, use a same-theme independent SVG.' if content_summary else ''))


def frozen_svg_template(packs,path):
    from .native_workspace import template_contract
    for pack in packs:
        if pack.get('mode')=='native-pptx':continue
        for layout in pack.get('layouts',[]):
            if layout.get('path')!=path:continue
            svg=layout.get('svg')
            if not isinstance(svg,str) or not svg:raise ValueError('Frozen SVG layout has no source: '+path)
            return dict(templateId=pack['id'],revision=pack['revision'],resourceHash=pack.get('resourceHash'),
                path=path,title=layout.get('title'),role=layout.get('role'),svgSha256=sha256(svg.encode('utf-8')).hexdigest(),
                templateContract=template_contract(path,svg),svg=svg)
    raise ValueError('Unknown frozen SVG templatePath; read ppt_context(method=templates) for exact allowed paths')

def context_part(kind,value,offset=0,*,limit=CONTEXT_BYTES,align_utf8=False):
    raw=json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    if not 0<=offset<=len(raw):raise ValueError('Context offset is outside the saved content')
    requested=offset
    if align_utf8:
        # Some clients prefetch a round byte offset in the middle of a CJK character.
        while 0<offset<len(raw) and raw[offset]&0xc0==0x80:
            offset-=1
    try:raw[:offset].decode('utf-8')
    except UnicodeDecodeError:raise ValueError('Use the exact nextOffset returned by the previous context part')
    if not requested and len(raw)<=limit:return value
    text=raw[offset:offset+limit].decode('utf-8',errors='ignore');end=offset+len(text.encode('utf-8'))
    result=dict(kind=kind,format='json-fragment',offset=offset,totalBytes=len(raw),nextOffset=end if end<len(raw) else None,text=text)
    if requested!=offset:
        result['requestedOffset']=requested
    return result


def hybrid_overview(route, template, background):
    """Only the frozen background is reused. Native-fill object maps stay on demand."""
    number=background['sourceSlide']
    pages=[dict(sourceSlide=number,role=p.get('role')) for p in template.get('pages',[])
           if p.get('sourceSlide')==number]
    sources=[{k:v for k,v in source.items() if k!='pages'} for source in route.get('ruleSources',[])]
    return (dict(route,ruleSources=sources),dict(template,pages=pages,
            guide=template.get('guide','')+' Read slideId for authoritative hybrid bounds, sourceSlide for objects.'))
