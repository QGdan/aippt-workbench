"""Prove actual generated PPTX retained original design parts, independently of model opinions."""
from pathlib import Path
import argparse,json,zipfile,posixpath,hashlib
from lxml import etree as E

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--project',required=True);parser.add_argument('--run',required=True);parser.add_argument('--source',required=True);parser.add_argument('--output',required=True);a=parser.parse_args()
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
