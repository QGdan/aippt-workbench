"""Measure Chinese type at slide scale and diagnose editable SVG text before delivery."""
import re
from functools import lru_cache
from PIL import ImageFont
from lxml import etree as E

from .foreground import font_file


@lru_cache(maxsize=32)
def face(name,bold):
    path=font_file(name,bold)
    if not path or not path.is_file():return None
    try:return ImageFont.truetype(str(path),256)
    except OSError:return None


def advance(text,pt,name='Microsoft YaHei',bold=False):
    font=face(name,bold)
    if font is None:return None
    return round(font.getlength(text)*pt/256*1280/960,1)


def flow_text(text,width,pt):
    """Keep numeric qualifications and punctuation together; suggest, never rewrite."""
    tokens=re.findall(r'(?:不超过|上限|约|至少|最多)?[0-9]+(?:[.,—–-][0-9]+)*(?:[ 　]?(?:万元|亿元|元|[%％]|周|件|人|月|日))?|[a-zA-Z]+|.',text)
    lines=[]
    line=''
    chunks=[]
    for token in tokens:
        if chunks and (token in '，。；、：！？）】》」』”’' or chunks[-1][-1] in '（【《「『“‘'):
            chunks[-1]+=token
        else:chunks.append(token)
    for token in chunks:
        size=advance(line+token,pt)
        if size is None:return None
        if line and size>width:
            lines.append(line)
            line=''
        line+=token
    if line:lines.append(line)
    return lines


def fit(page,scale,grid,cover):
    title=page['title']
    pt=scale['cover' if cover else 'title']
    width=round(grid['title'][2]*12.8)
    measured=advance(title,pt,bold=True)
    if measured is None:return dict(status='未找到微软雅黑，请按实际字体复测')
    items=[str(t) for t in page.get('bullets',[])]
    area=next((grid[k] for k in ('items','support','reading','detail','evidence','inputs') if k in grid),grid['title'])
    span=area[2]*12.8
    cols=len(items) if 'items' in grid and 'context' not in grid and items else 1
    available=max(1,(span-(cols-1)*24)/cols-24)
    if advance('正文',scale['body']) is None:return dict(status='未找到正文字体，待复测')
    rows=[flow_text(t,available,scale['body']) for t in items]
    line_count=max(map(len,rows),default=0) if cols>1 else sum(map(len,rows))
    needed=round(line_count*scale['body']*4/3*1.35+max(0,len(items)-1)*10/cols)
    risks=[]
    if measured>width:risks.append('题名需分行或扩大标题区')
    if needed>area[3]*7.2:risks.append('逐条原文超高，按含义重组或改用宽区')
    if any(advance(line,scale['body'])>available for r in rows for line in r):risks.append('单个词组过宽，保留数字单位并扩栏')
    if any(line.startswith(('与','及','和','或')) and len(line)<=7 for r in rows for line in r[1:]):
        risks.append('短续行，拆成标签和值')
    return dict(titleWidth=measured,titleRoom=width,bodyLines=line_count,
                bodyHeight=needed,bodyRoom=round(area[3]*7.2),risks=risks)


QUANTITY = re.compile(
    r'(?:约|不超过|不低于|上限|合计|总计|预计|至少|最多|[¥￥$])?'
    r'[-+]?\d+(?:[.,–—-]\d+)*(?:亿元|万元|元|万|亿|%|％|人次|人|件|天|周|月|年|小时|项|家|次|倍)?[以上下+]*')


def plain_quantities(svg, body_pt):
    """Keep authored values editable and at most body-sized before measuring both candidates."""
    tree=E.fromstring(svg.encode(),parser=E.XMLParser(resolve_entities=False,no_network=True))
    changed=False
    for text in tree.xpath('//*[local-name()="text"]'):
        isolated=QUANTITY.fullmatch(''.join(''.join(text.itertext()).split()))
        for run in [text,*text.xpath('.//*[local-name()="tspan"]')]:
            if not isolated and (run is text or not QUANTITY.fullmatch(''.join(''.join(run.itertext()).split()))):
                continue
            # An inline numeral in a fixed title follows its surrounding type.
            if not isolated:
                for key in ('font-size','font-weight','fill'):
                    if key in run.attrib:
                        del run.attrib[key]
                        changed=True
                continue
            raw=next((n.get('font-size') for n in [run,*run.iterancestors()] if n.get('font-size')),None)
            if raw and re.fullmatch(r'\d+(?:\.\d+)?(?:pt|px)?',raw):
                pt=float(raw[:-2]) if raw.endswith('pt') else float(raw.removesuffix('px'))*.75
                if pt>body_pt:
                    run.set('font-size',f'{body_pt/0.75:.3f}')
                    changed=True
            if run.get('font-weight')!='normal':
                run.set('font-weight','normal')
                changed=True
            if run.get('fill') and any(n.get('fill','').startswith('#') for n in run.iterancestors()):
                del run.attrib['fill']
                changed=True
    return E.tostring(tree,encoding='unicode') if changed else svg


def inspect_svg(svg,plan,book=None):
    """Only advise on direct text in translated semantic groups. Office remains authoritative."""
    tree=E.fromstring(svg.encode(),parser=E.XMLParser(resolve_entities=False))
    zones={key:v for v in (plan or {}).get('flow',[]) for key in v.get('newIds',[]) if v.get('box')}
    issues=[]
    sizes={}
    for group in tree:
        key=group.get('id')
        if key not in zones:continue
        width=zones[key]['box'][2]
        for node in group.xpath('./*[local-name()="text"]'):
            plain=(book or {}).get('plainData')
            attrs={**{k:v for k,v in group.attrib.items() if k.startswith('font-')},**node.attrib} if plain else node.attrib
            parts=node.xpath('./*[local-name()="tspan"]') or [node]
            if plain and node not in parts and (node.text or '').strip():
                parts=[node,*parts]
            for part in parts:
                text=''.join(part.itertext()).strip()
                if plain and part is node and len(parts)>1:text=node.text.strip()
                if not text:continue
                style={**attrs,**part.attrib}
                try:
                    raw=style['font-size']
                    pt=float(raw[:-2]) if raw.endswith('pt') else float(raw.removesuffix('px'))*.75
                    x=float(style.get('x','0'))
                except (KeyError,ValueError):continue
                sizes[key]=max(sizes.get(key,0),pt)
                risks=[]
                if book and book.get('revision') == 2:
                    zone = zones[key]
                    role = zone.get('typeRole') or ('qualification' if zone.get('priority')=='qualification' else 'body')
                    floor = book['typePt'][role] if book['mode']=='reading' else 18
                    if pt < floor:
                        risks.append(f'低于当前阅读场景参考 {floor} pt')
                    if not plain and role == 'number' and pt <= book['typePt']['body']:
                        risks.append('关键数字未形成字号层级，核对字重和位置')
                elif pt<18:risks.append('投影小字')
                if text[0] in '，。；、：！？）】》」』”’' or text[-1] in '（【《「『“‘':
                    risks.append('复核行首行尾标点')
                if len(text)<=7 and text.startswith(('与','及','和','或')):risks.append('短续行，按语义重组')
                family=style.get('font-family','').split(',')[0].strip(" '")
                length=advance(text,pt,family,style.get('font-weight') in ('bold','700','800','900')) if family else None
                if length is None:risks.append('字体未实测')
                elif 'transform' not in style:
                    left=x-length*{'middle':.5,'end':1}.get(style.get('text-anchor'),0)
                    if left< -1 or left+length>width+1:risks.append('字宽超出组，扩区或断行')
                if risks:issues.append(dict(group=key,text=text[:32],pt=round(pt,1),risks=risks))
    primary=[size for k,size in sizes.items() if zones[k].get('priority')=='primary']
    if primary and any(size>=max(primary) for k,size in sizes.items() if zones[k].get('priority')=='qualification'):
        issues.append(dict(risks=['限定文字与主信息同级，复核首眼焦点']))
    return issues
