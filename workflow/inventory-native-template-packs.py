"""Create a private native-object and font inventory for current native template packs."""
import argparse,json,hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.template_library import manifests,pack_folder
from pptflow.office_bridge import walk_native_shapes
from pptx import Presentation

def font_names(shape):
    found=set()
    if getattr(shape,'has_text_frame',False):
        for para in shape.text_frame.paragraphs:
            for run in para.runs:
                if run.font.name:found.add(run.font.name)
    if getattr(shape,'has_table',False):
        for row in shape.table.rows:
            for cell in row.cells:
                for para in cell.text_frame.paragraphs:
                    for run in para.runs:
                        if run.font.name:found.add(run.font.name)
    return sorted(found)

def object_record(shape,path,bounds,roles,protected,replaceable,pictures):
    text=getattr(shape,'text','') or ''
    shape_id=str(getattr(shape,'shape_id',''))
    role=roles.get(shape_id)
    kind=str(shape.shape_type)
    if role=='picture' or shape_id in pictures:role='picture'
    if shape_id in protected:role='protected'
    if shape_id in replaceable:role='declared-replaceable'
    box=[round(v,2) for v in bounds] if bounds is not None else None
    return dict(path='/'.join(map(str,path)),shapeId=shape_id,name=getattr(shape,'name',''),kind=kind,boxPt=box,
        textPresent=bool(text.strip()),textCharacters=len(text.strip()),textParagraphs=len(getattr(getattr(shape,'text_frame',None),'paragraphs',[])),
        directFonts=font_names(shape),role=role or 'unclassified')

def build():
    output=[]
    for pack in manifests():
        if pack.get('mode')!='native-pptx':continue
        folder=pack_folder(pack['id']); source=(folder/pack['nativePptx']).resolve(); data=source.read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        presentation=Presentation(str(source)); profiles={str(p['sourceSlide']):p for p in (pack.get('adaptation') or {}).get('pages',[])}
        pages=[]
        for number,slide in enumerate(presentation.slides,1):
            profile=profiles.get(str(number),{})
            roles={str(k):v for k,v in (profile.get('textRoles') or {}).items()}
            pictures={str(p['shapeId']) for p in profile.get('pictureSlots',[])}
            protected={str(v) for v in profile.get('protectedTopLevelShapeIds',[])}
            replaceable={str(v) for v in profile.get('replaceableShapeIds',[])}
            objects=[object_record(shape,path,bounds,roles,protected,replaceable,pictures)
                     for shape,path,_,bounds in walk_native_shapes(slide.shapes)]
            pages.append(dict(page=number,slideId=slide.slide_id,layout=str(slide.slide_layout.part.partname),
                master=str(slide.slide_layout.slide_master.part.partname),profileRole=profile.get('role'),
                adapted=bool(profile),declaredTextSlots=len(roles),declaredPictureSlots=len(pictures),
                declaredReplaceable=len(replaceable),objectCount=len(objects),textObjectCount=sum(o['textPresent'] for o in objects),
                pictureCount=sum(o['kind']=='PICTURE (13)' for o in objects),objects=objects,
                preview=f'public/{number:02d}.jpg' if (folder/'public'/f'{number:02d}.jpg').is_file() else None))
        output.append(dict(id=pack['id'],revision=pack['revision'],title=pack['title'],sourceSha256=digest,
            sourceBytes=len(data),slideCount=len(pages),adaptedPages=sum(p['adapted'] for p in pages),
            declaredTypography=(pack.get('theme') or {}).get('typography',{}),pages=pages))
    return output

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=ROOT/'.aippt/template-packs/native-object-inventory.json');a=p.parse_args()
    packs=build();a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(dict(createdBy='inventory-native-template-packs.py',packs=packs,
        totals=dict(packs=len(packs),pages=sum(v['slideCount'] for v in packs),adaptedPages=sum(v['adaptedPages'] for v in packs))),ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(output=str(a.output),packs=len(packs),pages=sum(v['slideCount'] for v in packs),
        adaptedPages=sum(v['adaptedPages'] for v in packs),unprofiledPages=sum(v['slideCount']-v['adaptedPages'] for v in packs)),ensure_ascii=False))
if __name__=='__main__':main()
