"""核对实际 PPTX 流程图的箭头落点、原生连接绑定及 Office 文字与路径的相交线索。"""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.agent.process_geometry import geometry,report_for
from pptflow.audit import inspect_office
from pptflow.runtime import read_json,sha256

def inspect_build(build,slide_id):
    build=Path(build).resolve()
    _,report,_=inspect_office(build)
    pages=read_json(build/'project.json')['deck']['slides']
    number=next((i for i,p in enumerate(pages,1) if p['slideId']==slide_id),None)
    if not number:raise ValueError('未找到指定的实际构建页')
    return dict(slideId=slide_id,buildId=build.name,pptxSha256=sha256(build/'deck.pptx'),
                **report_for(geometry(build/'deck.pptx',number),report,number))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build',type=Path);parser.add_argument('--slide',required=True)
    args=parser.parse_args()
    print(json.dumps(inspect_build(args.build,args.slide),ensure_ascii=False,indent=2))
