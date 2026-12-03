"""Prove actual generated PPTX retained original design parts, independently of model opinions."""
from pathlib import Path
import argparse,json,zipfile,posixpath,hashlib
from lxml import etree as E


def adaptation_fidelity(source,actual,filled,profile):
    """Check declared content replacements; do not demand a fill-only package."""
    ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
    def semantic(node):
        return [node.tag,sorted(node.attrib.items()),node.text.strip() if node.text and node.text.strip() else '',[semantic(c) for c in node if isinstance(c.tag,str)]]
    def design(node,overrides):
        import copy
        node=copy.deepcopy(node)
        for shape in node.iter():
            if E.QName(shape).localname!='sp':continue
            ident=shape.find('p:nvSpPr/p:cNvPr',ns)
            if ident is not None and int(ident.get('id')) in overrides:
                ident.attrib.pop('name',None);ext=shape.find('p:spPr/a:xfrm/a:ext',ns)
                if ext is not None:ext.attrib.pop('cx',None)
        for body in node.findall('.//p:txBody',ns):body.getparent().remove(body)
        return semantic(node)
    checked=0;pages=[]
    with zipfile.ZipFile(source) as before,zipfile.ZipFile(actual) as after:
        for i,fill in enumerate(filled,1):
            item=next(p for p in profile['adaptation']['pages'] if p['sourceSlide']==fill['sourceSlide'])
            allowed=set(item.get('replaceableShapeIds',[]));removed=set(fill['replaceShapeIds']);assert removed<=allowed
            old=E.fromstring(before.read(f"ppt/slides/slide{fill['sourceSlide']}.xml"));new=E.fromstring(after.read(f'ppt/slides/slide{i}.xml'))
            def roots(root):return {int(s.find('.//p:cNvPr',ns).get('id')):s for s in root.find('p:cSld/p:spTree',ns) if s.find('.//p:cNvPr',ns) is not None}
            original=roots(old);result=roots(new);overrides={v['shapeId'] for v in item.get('textBoxOverrides',[])}
            for ident,shape in original.items():
                if ident in removed:assert ident not in result;continue
                assert ident in result,('Protected shape missing',i,ident)
                assert design(shape,overrides)==design(result[ident],overrides),('Protected original geometry/fills changed',i,ident)
                checked+=1
            pages.append(dict(page=i,sourceSlide=fill['sourceSlide'],replacedShapeIds=sorted(removed),addedRootObjects=len(set(result)-set(original)),protectedOriginalObjects=len(original)-len(removed)))
        shared=[n for n in before.namelist() if n in after.namelist() and n.startswith(('ppt/media/','ppt/theme/','ppt/slideMasters/','ppt/slideLayouts/'))]
        assert all(before.read(n)==after.read(n) for n in shared),'Original shared design resource changed'
    return dict(status='declared_original_design_preserved',pages=pages,protectedRootObjectsChecked=checked,originalSharedResourcesByteIdentical=len(shared),sourceSha256=hashlib.sha256(Path(source).read_bytes()).hexdigest(),outputSha256=hashlib.sha256(Path(actual).read_bytes()).hexdigest(),textFrameExceptions='Only the explicitly declared title frame width/name; filled text is expected to change.',visualApproval='Requires actual page inspection; structural fidelity is not a visual verdict.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--project');parser.add_argument('--run');parser.add_argument('--directory');parser.add_argument('--profile');parser.add_argument('--source',required=True);parser.add_argument('--output',required=True);a=parser.parse_args()
    if a.directory:
        case=Path(a.directory);journal=json.loads((case/'journal.json').read_text(encoding='utf8'));root=Path('aippt-projects')/journal['url'].strip('/').split('/')[-1]
        filled=json.loads((root/'ai-runs'/journal['create']/'codex/authoring/original-adaptation/filled-pages.json').read_text(encoding='utf8'))
        build=root/'builds'/journal.get('finalBuildId',journal.get('refineBuildId',journal['createBuildId']))
        report=adaptation_fidelity(Path(a.source),build/'deck.pptx',filled,json.loads(Path(a.profile).read_text(encoding='utf8')))
        output=Path(a.output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,ensure_ascii=False));return
    if not a.project or not a.run:parser.error('use --directory/--profile or legacy --project/--run')
    root=Path(a.project);folder=root/'ai-runs'/a.run/'upstream-studio/native-template'
    report=json.loads((folder/'quality/polish-report.json').read_text());build=root/'builds'/report['buildId'];filled=json.loads((folder/'filled-pages.json').read_text());source=Path(a.source)
    ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
    with zipfile.ZipFile(source) as original,zipfile.ZipFile(build/'deck.pptx') as actual:
        assert set(original.namelist())==set(actual.namelist()),'Unexpected PPTX part insertion/deletion'
        presentation=E.fromstring(original.read('ppt/presentation.xml'));listing=list(presentation.find('p:sldIdLst',ns))
        relationships={r.get('Id'):r.get('Target') for r in E.fromstring(original.read('ppt/_rels/presentation.xml.rels'))}
        used=[]
        for page in filled:
            slide=listing[page['sourceSlide']-1];name=posixpath.normpath(posixpath.join('ppt',relationships[slide.get('{'+ns['r']+'}id')]))
            before=E.fromstring(original.read(name));after=E.fromstring(actual.read(name))
            for tree in (before,after):
                for text in tree.findall('.//p:txBody',ns):text.getparent().remove(text)
            assert E.tostring(before)==E.tostring(after),'Original design geometry/fills changed: '+name
            used.append(name)
        untouched=[name for name in original.namelist() if name not in {*used,'ppt/presentation.xml'}]
        assert all(original.read(name)==actual.read(name) for name in untouched),'Original media/theme/relationship changed'
        value=dict(status='original_design_preserved',sourceSlides=[p['sourceSlide'] for p in filled],actualPages=len(filled),addedShapes=0,originalGeometryAndFillsUnchanged=True,untouchedParts=len(untouched),mediaThemesRelationshipsByteIdentical=True,sourceSha256=hashlib.sha256(source.read_bytes()).hexdigest(),outputSha256=hashlib.sha256((build/'deck.pptx').read_bytes()).hexdigest(),modelVisualRemainingIssues=len(report['remainingIssues']),modelVisualRounds=len(report['visualRounds']),userVisualApproval=False)
    output=Path(a.output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(value,ensure_ascii=False))
if __name__=='__main__':main()
