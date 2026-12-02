"""Pair preview images with PPT references without opening any PPT bytes."""
from pathlib import Path
import re


def quark_identity(fid):
    """Compare official FIDs by their stable identity, retaining full FIDs for calls."""
    return fid.rsplit('|',1)[-1] if '|' in fid and fid.rsplit('|',1)[-1] else fid


def stem(name):
    value=Path(name).stem.lower()
    value=re.sub(r'\.pptx?$','',value)
    value=re.sub(r'(?:预览图|预览|效果图|总览图|总览|缩略图|preview|overview|thumbnail|cover)$','',value)
    return re.sub(r'[\s_\-—.（）()【】\[\]]+','',value)


def pair_inventory(items):
    ppts={};images=[]
    for item in items:
        name=item['name'];key=(str(item.get('parent','')),stem(name))
        if Path(name).suffix.lower() in ('.pptx','.ppt'):ppts.setdefault(key,[]).append(item)
        elif Path(name).suffix.lower() in ('.png','.jpg','.jpeg','.webp'):images.append(item)
    for image in images:
        key=(str(image.get('parent','')),stem(image['name']));candidates=ppts.get(key,[])
        if not candidates and not key[1]:candidates=[p for (parent,_),values in ppts.items() if parent==key[0] for p in values]
        record=dict(title=candidates[0]['name'] if len(candidates)==1 else image['name'],pptRef=candidates[0]['ref'] if len(candidates)==1 else '',previewRef=image['ref'],folder=key[0],source=image.get('source','external'),candidateRefs=[p['ref'] for p in candidates] if len(candidates)>1 else [])
        for key in ('previewFile','previewUrl'):
            if image.get(key):record[key]=image[key]
        yield record


def local_inventory(folder):
    root=Path(folder).resolve()
    if not root.is_dir():raise ValueError('请提供实际的外部资源目录')
    for file in root.rglob('*'):
        if file.is_file() and file.suffix.lower() in ('.ppt','.pptx','.png','.jpg','.jpeg','.webp'):
            yield dict(name=file.name,parent=str(file.parent.relative_to(root)),ref=file.as_uri(),source='local-external',**(dict(previewFile=str(file)) if file.suffix.lower() not in ('.ppt','.pptx') else {}))


def quark_inventory(rows):
    # Official browse artifacts preserve these fields; cloud paths are not local filenames.
    for row in rows:
        if not row.get('fid') or not row.get('filename') or str(row.get('file_type'))=='0' or row.get('category')==0:continue
        # The official client returns signed FIDs: signatures can differ for the
        # same parent within one listing. Its final pipe component is identity;
        # retain full file FIDs for subsequent official API calls.
        parent=str(row.get('parent_fid',''))
        parent=quark_identity(parent)
        value=dict(name=row['filename'],parent=parent,ref='quark:'+row['fid'],source='quark')
        if row.get('big_thumbnail'):value['previewUrl']=row['big_thumbnail']
        yield value
