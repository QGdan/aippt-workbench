"""Prepare editable flow SVG for native export, without rewriting a path or changing copy."""
from copy import deepcopy
import math
import re

from lxml import etree as E

from .native_workspace import expand_group_markers,tag,xml


_HEX=re.compile(r'#[0-9a-fA-F]{6}')
_NUMBER=r'-?(?:\d+(?:\.\d*)?|\.\d+)'
_TRANSLATION=re.compile(rf'\s*translate\(\s*({_NUMBER})[,\s]+({_NUMBER})\s*\)\s*')


def _align_markers(root):
    """Specialize only simple solid arrowheads; shared definitions keep their original color."""
    markers={m.get('id'):m for m in root.iter(tag('marker')) if m.get('id')}
    used=set(root.xpath('//@id'));variants={};adjusted=0
    if not markers:return 0
    for node in root.xpath('//*[@marker-start or @marker-end]'):
        if node.tag not in {tag(n) for n in ('line','path','polyline','polygon')}:continue
        chain=[node,*node.iterancestors()]
        if any(n.tag in (tag('defs'),tag('marker')) or n.get('style') or n.get('class') for n in chain):continue
        stroke=next((n.get('stroke') for n in chain if n.get('stroke')),None)
        if not stroke or not _HEX.fullmatch(stroke):continue
        for attr in ('marker-start','marker-end'):
            match=re.fullmatch(r'url\(#([\w.-]+)\)',node.get(attr,''))
            if not match or match[1] not in markers:continue
            marker=markers[match[1]]
            if len(marker)!=1 or marker.get('style') or marker.get('class') or marker.get('stroke') not in (None,'none'):continue
            shape=marker[0];fill=shape.get('fill','')
            if (shape.tag not in (tag('path'),tag('polygon')) or shape.get('stroke') not in (None,'none') or
                    shape.get('style') or shape.get('class') or shape.get('id') or len(shape) or
                    not _HEX.fullmatch(fill) or fill.lower()==stroke.lower()):continue
            key=(match[1],stroke.lower())
            if key not in variants:
                name=f'{match[1]}-{stroke[1:].lower()}'
                while name in used:name+='-copy'
                variant=deepcopy(marker);variant.set('id',name);variant[0].set('fill',stroke)
                marker.getparent().append(variant);used.add(name);variants[key]=name
            node.set(attr,'url(#'+variants[key]+')');adjusted+=1
    return adjusted


def _fit_baselines(root,plan):
    """Clamp a lone label to its planned frame; never shrink or split a business statement."""
    moves=[]
    zones={row['newIds'][0]:row['box'] for row in (plan or {}).get('flow',[])
           if len(row.get('newIds',[]))==1 and row.get('box')}
    for group in root.findall(tag('g')):
        box=zones.get(group.get('id'))
        if not box or len(group)!=1 or group[0].tag!=tag('text') or len(group[0]):continue
        node=group[0];offset=_TRANSLATION.fullmatch(group.get('transform',''))
        if not offset or [float(offset[1]),float(offset[2])]!=list(box[:2]):continue
        if any(n.get(k) for n in (root,group,node) for k in ('style','class','dominant-baseline','baseline-shift','dy','rotate','data-pptx-frame')):continue
        if node.get('transform') or root.get('transform'):continue
        try:
            if list(map(float,group.get('data-pptx-bounds','').split()))!=list(box):continue
            size=float(node.get('font-size',group.get('font-size','')).removesuffix('px'))
            baseline=float(node.get('y',''))
        except ValueError:continue
        if not math.isfinite(size) or not math.isfinite(baseline) or size<=0:continue
        # Native anchored text needs .95em above and .30em below; the SVG checker
        # uses .85em above and .35em below. Intersect both supported ranges.
        top=max(.95*size,12);bottom=box[3]-.35*size
        if top>bottom:continue
        fitted=min(max(top,baseline),bottom)
        if abs(fitted-baseline)<.001 or abs(fitted-baseline)>.35*size:continue
        node.set('y',str(round(fitted,4)))
        moves.append(dict(group=group.get('id'),fromY=baseline,toY=round(fitted,4)))
    return moves


def prepare(svg,plan):
    root=xml(svg)
    if root.find('.//'+tag('style')) is not None:return svg,{}
    expanded=expand_group_markers(root)
    arrows=_align_markers(root);moves=_fit_baselines(root,plan)
    if not (arrows or moves or expanded):return svg,{}
    return E.tostring(root,encoding='unicode'),dict(markerColors=arrows,baselines=moves,expandedMarkers=expanded)
