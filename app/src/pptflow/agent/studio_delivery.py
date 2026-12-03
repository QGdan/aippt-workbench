"""Host receipts for scoped SVG edits, speaker notes and actual Office exports."""
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256 as digest
import re
from lxml import etree as E
from ..runtime import read_json,sha256


def resource(root,relative):
    path=Path(relative);target=(Path(root)/path).resolve()
    if path.is_absolute() or not target.is_relative_to(Path(root).resolve()):raise ValueError('Delivery resource must stay inside project')
    return target


def svg_changes(previous,current):
    def parts(file):
        root=E.parse(str(file),E.XMLParser(resolve_entities=False,no_network=True,remove_blank_text=True,remove_comments=True)).getroot()
        modules={}
        for i,node in enumerate(root):
            ident=node.get('id',f'unnamed-{i}')
            if ident in modules:ident+=f'#{i}'
            modules[ident]=digest(E.tostring(node,method='c14n')).hexdigest()
        return dict(root.attrib),modules
    old_root,old=parts(previous);new_root,new=parts(current)
    return dict(bytesUnchanged=sha256(previous)==sha256(current),rootAttributesUnchanged=old_root==new_root,
        changedModules=sorted(k for k in old.keys()&new.keys() if old[k]!=new[k]),
        addedModules=sorted(new.keys()-old.keys()),removedModules=sorted(old.keys()-new.keys()))


def delivery_receipt(root,current,pages,exported,*,source=None,before=None,scope):
    root=Path(root);current=Path(current);build=resource(root,Path('builds')/exported['buildId'])
    pptx=build/'deck.pptx'
    result=dict(buildId=exported['buildId'],projectToken=exported.get('projectToken'),
        requestedSlides=sorted(scope),limitations=['SVG module equality is structural, not an independent factual or visual assessment.'],
        export=dict(status='unverified',renderer=exported['renderer']),comparison=dict(status='not_applicable_new_deck'))
    if pptx.is_file():result['export']['pptxSha256']=sha256(pptx)
    from ..checks import native_content
    result['content']=native_content(pptx,pages)
    if exported.get('officeReport'):
        file=resource(build,exported['officeReport'])
        if file.is_file() and pptx.is_file():
            report=read_json(file);artifacts=[]
            for item in report.get('artifacts',[]):
                path=resource(file.parent,item['file'])
                artifacts.append(dict(file=item['file'],sha256=item.get('sha256'),verified=path.is_file() and sha256(path)==item.get('sha256')))
            expected={'deck.pdf',*[f'slide-{i:03d}.png' for i in range(1,len(pages)+1)]}
            verified=(report.get('status')=='completed' and report.get('sourceUnchanged') is True
                and report.get('sourceSha256')==sha256(pptx) and report.get('slideCount')==len(pages)
                and expected<={a['file'] for a in artifacts if a['verified']} and all(a['verified'] for a in artifacts))
            result['export'].update(status='verified' if verified else 'unverified',report=str(file.relative_to(root)),
                reportSha256=sha256(file),sourceSha256=report.get('sourceSha256'),artifacts=artifacts,
                sameBuildPptxPdfAndImages=bool(verified))
    if source:
        rows=[]
        for number,page in enumerate(pages,1):
            previous=resource(root,Path(source['project'])/'svg_output'/f'{number:03d}.svg')
            latest=current/'svg_output'/f'{number:03d}.svg'
            row=dict(slideId=page['slideId'],inScope=page['slideId'] in scope,status='unavailable')
            if previous.is_file() and latest.is_file():row.update(status='compared',**svg_changes(previous,latest))
            rows.append(row)
        outside=[r for r in rows if not r['inScope']]
        result['comparison']=dict(status='compared',pages=rows,outsideScopeSvgUnchanged=
            all(r['status']=='compared' and r['bytesUnchanged'] for r in outside) if outside else None,
            speakerNotes=dict(status='unavailable'))
        previous=resource(root,Path('builds')/before['buildId']/'deck.pptx') if before else None
        if previous and previous.is_file() and pptx.is_file():
            with ZipFile(previous) as old,ZipFile(pptx) as new:
                def notes(package):
                    return {name:package.read(name) for name in package.namelist()
                        if name.startswith('ppt/notesSlides/notesSlide') and name.endswith('.xml')}
                a,b=notes(old),notes(new)
                result['comparison']['speakerNotes']=dict(status='compared',allUnchanged=a==b,
                    changedParts=sorted(name for name in a.keys()|b.keys() if a.get(name)!=b.get(name)))
    return result
