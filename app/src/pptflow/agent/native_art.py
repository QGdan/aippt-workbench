"""Bound graphic sets inside authenticated native groups. Changes are reversible."""
from hashlib import sha256
from typing import Literal

from lxml import etree as E
from pydantic import Field

from ..contracts import Model
from .foreground import EditorialBlueprint,EditorialPage,EditorialDirection
from .native_template import NS

# Group, fixed children, then optional children in the order of the named sets.
BLUE_GOLD='aff4331efa9039e1e18de1d643c141848aa02cd678b8d46d87d63bce6dbad982'
ART={
    6: (('bulbs','灯泡图标'),('accents','底部短线')),
    23: (('arrows','阶段箭头图标'),),
}
MEMBERS={
    6: [(2,[3,4],17,16),(21,[22,23],28,24),(38,[54,55],57,56)],
    23: [(47,[3,4],5),(48,[19,20],21),(49,[33,34],35),(50,[26,27],28),(12,[13],14)],
}

class ArtworkChoice(Model):
    key:str
    action:Literal['keep','hide']
    reason:str=Field(min_length=1,max_length=240)

class AssetPlan(Model):
    mainSource:Literal['native','registered','editable','generated']
    purpose:str=Field(min_length=1,max_length=480)
    optionalArtwork:list[ArtworkChoice]=Field(default_factory=list,max_length=12)

class AssetBlueprint(EditorialBlueprint):
    assetPlan:AssetPlan

class AssetPage(EditorialPage):
    blueprint:AssetBlueprint

class AssetDirection(EditorialDirection):
    pages:list[AssetPage]


def inventory(pack,selection):
    number=selection.get('sourceSlide')
    binding=selection.get('narrativeBinding') or {}
    if (pack.get('id')!='blue-gold-sail' or number not in ART or binding.get('sourceSha256')!=BLUE_GOLD
            or binding.get('sourceSlide')!=number or pack['adaptation']['sourceSha256']!=BLUE_GOLD):
        return None
    members=MEMBERS[number]
    if not {row[0] for row in members} <= {g['groupId'] for g in binding['groups']}:
        raise ValueError('原生组件分组与适配声明不一致')
    return dict(sourceSlide=number,groups=[dict(groupId=g,fixed=ids) for g,ids,*_ in members],
                optional=[dict(key=key,label=label,shapeIds=[row[i+2] for row in members])
                          for i,(key,label) in enumerate(ART[number])])


def choices(plan,spec):
    actions={item.key:item.action for item in plan.optionalArtwork}
    expected={item['key'] for item in spec['optional']} if spec else set()
    if len(actions)!=len(plan.optionalArtwork) or set(actions)!=expected:
        raise ValueError('optionalArtwork 须逐项且仅一次选择本页可选组件 '+str(sorted(expected)))
    return actions


def fingerprint(node):
    return sha256(E.tostring(node,method='c14n',exclusive=True)).hexdigest()


def apply(root,spec,actions):
    """Resolve nested IDs in their original parents. Never touch group timing or transforms."""
    number=spec['sourceSlide']
    tree=root.find('p:cSld/p:spTree',NS)
    targets={a for el in root.iter() for k,a in el.attrib.items() if E.QName(k).localname in ('spid','spId')}
    recorded=[]
    for parent,fixed,*optional in MEMBERS[number]:
        groups=tree.xpath('./p:grpSp[p:nvGrpSpPr/p:cNvPr/@id=$id]',namespaces=NS,id=str(parent))
        if len(groups)!=1:raise ValueError('原生组合路径已变化')
        for ident in fixed+optional:
            nodes=groups[0].xpath('./p:sp[p:nvSpPr/p:cNvPr/@id=$id]',namespaces=NS,id=str(ident))
            if len(nodes)!=1 or any(t.strip() for t in nodes[0].xpath('.//a:t/text()',namespaces=NS)):
                raise ValueError('原生图形已变化或包含正文')
            shape=nodes[0]
            nv=shape.find('p:nvSpPr/p:cNvPr',NS)
            action='keep' if ident in fixed else actions[ART[number][optional.index(ident)][0]]
            if action=='hide':
                if str(ident) in targets or shape.xpath('.//a:hlinkClick|.//a:hlinkHover',namespaces=NS):
                    raise ValueError('有独立动画或交互的原生对象不可隐藏')
                nv.set('hidden','1')
            recorded.append(dict(groupId=parent,shapeId=ident,action=action,sha256=fingerprint(shape)))
    return recorded


def fit_decision_text(root,spec,actions):
    """Blue-gold slide 6, group-local coordinates in points. Leave all graphic transforms intact."""
    if spec['sourceSlide']!=6:raise ValueError('三栏文字适配只用于蓝金第 6 页')
    def text(group,ident):
        matches=root.xpath('./p:cSld/p:spTree/p:grpSp[p:nvGrpSpPr/p:cNvPr/@id=$g]/p:sp[p:nvSpPr/p:cNvPr/@id=$i]',
                           namespaces=NS,g=str(group),i=str(ident))
        if len(matches)!=1:raise ValueError('原生文字框分组不符')
        return matches[0]
    def line_spacing(shape,percent):
        for pct in shape.findall('p:txBody/a:p/a:pPr/a:lnSpc/a:spcPct',NS):
            pct.set('val',str(percent*1000))
    title=text(10,7)
    line_spacing(title,115)
    title.find('p:txBody/a:bodyPr',NS).set('bIns','0')
    for group,heading,detail,ordinal in [(2,18,19,20),(21,29,32,35),(38,58,59,60)]:
        number=text(group,ordinal)
        if len(''.join(number.itertext()).strip())<=3:
            body=number.find('p:txBody/a:bodyPr',NS)
            body.set('anchor','ctr')
            body.set('bIns','0')
        label,copy=text(group,heading),text(group,detail)
        # Each 246.91 pt arch has 11.75 pt inner gutters on both sides.
        # Reclaim 5 pt per side without growing or moving the card.
        xf=copy.find('p:spPr/a:xfrm',NS)
        off,extent=xf.find('a:off',NS),xf.find('a:ext',NS)
        off.set('x',str(int(off.get('x'))-5*12700))
        extent.set('cx',str(int(extent.get('cx'))+10*12700))
        line_spacing(copy,125)
        if actions['bulbs']=='hide':
            for shape in (label,copy):
                pos=shape.find('p:spPr/a:xfrm/a:off',NS)
                pos.set('y',str(int(pos.get('y'))-22*12700))
