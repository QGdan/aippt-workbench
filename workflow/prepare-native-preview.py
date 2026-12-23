"""登记已关联制作包或指定图库编号的本机原件，提取内置图和所选页对象。--render 额外用 PowerPoint 导出该页。"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.runtime import runtime
from pptflow.template_sources import prepare

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--pack')
    source.add_argument('--code',help='图库编号，与 --source 联用，按人工指定的本机副本登记')
    parser.add_argument('--source',type=Path)
    parser.add_argument('--page',type=int,required=True)
    parser.add_argument('--render',action='store_true')
    args=parser.parse_args()
    if bool(args.source)!=bool(args.code):parser.error('--source 与 --code 必须同时提供')
    print(json.dumps(prepare(runtime(),args.pack,args.page,args.render,code=args.code,local_file=args.source),ensure_ascii=False))
