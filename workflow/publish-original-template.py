"""Publish an already rendered private original PPTX, without rebuilding its design."""
from pathlib import Path
import argparse,hashlib,sys,shutil,json
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.runtime import write_json,read_json,sha256
from pptflow.agent.native_template import slide_catalog

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--render',required=True);p.add_argument('--id',required=True);p.add_argument('--title',required=True);p.add_argument('--revision',type=int,required=True);p.add_argument('--profile',required=True,help='Reviewed theme and optional declared adaptation areas JSON');a=p.parse_args()
    import re
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,63}',a.id):p.error('Invalid private pack ID')
    source=Path(a.source).resolve();render=Path(a.render).resolve();report=read_json(render/'office-result.json')
    assert report['status']=='completed' and report['sourceSha256']==sha256(source) and report['sourceUnchanged']
    catalog=slide_catalog(source.read_bytes());assert len(catalog)==report['slideCount']
    dest=ROOT/'.aippt/template-packs'/a.id;public=dest/'public';public.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,dest/'original.pptx');shutil.copyfile(source,public/'template.pptx')
    from PIL import ImageDraw
    sheet=Image.new('RGB',(1600,((len(catalog)+4)//5)*205),'white');draw=ImageDraw.Draw(sheet);slides=[]
    for i,page in enumerate(catalog,1):
        name=f'{i:02d}.jpg';file=render/f'slide-{i:03d}.png'
        assert any(v['file']==file.name and v['sha256']==sha256(file) for v in report['artifacts'])
        with Image.open(file) as image:
            image.convert('RGB').save(public/name,quality=92);image.thumbnail((310,175));x=((i-1)%5)*320;y=((i-1)//5)*205;sheet.paste(image,(x,y));draw.text((x+8,y+178),str(i),fill='black')
        slides.append(dict(title=f'原版第{i}页',image=f'/template-library/{a.id}/{name}'))
    sheet.save(public/'overview.png');write_json(public/'preview.json',dict(renderer='Microsoft PowerPoint',slides=slides,sourceFile='template.pptx',packRevision=a.revision))
    profile=read_json(Path(a.profile))
    write_json(dest/'pack.json',dict(schemaVersion=1,id=a.id,revision=a.revision,title=a.title,mode='native-pptx',nativePptx='original.pptx',description='原版PPTX页面与对象直接套用，只填充已有文字；保留原背景、渐变、照片裁切、字体和原生图形，不增加遮盖色块。需明确选择此模板；自动选型暂不包含此原版包。',categories=['工作汇报','原版模板'],theme=profile['theme'],layouts=[],rules=['必须保留原版页面与原生对象。','禁止新增大面积纯色遮盖板、标题栏、卡片或页脚底板。','文字应适应原版的空间与字级；不能为了塞入长文重画模板。','模板样例数字、英语占位和原主题不是任务事实。'],provenance=dict(method='Original PPTX native text-object fill',sourceSha256=sha256(source),originalUnmodified=True)))
    pack=read_json(dest/'pack.json');pack.update(profile)
    if profile.get('adaptation'):pack['provenance']['method']='Original PPTX declared content adaptation; pinned clone + existing native export'
    write_json(dest/'pack.json',pack)
    print(json.dumps(dict(status='published_original',id=a.id,revision=a.revision,pages=len(slides)),ensure_ascii=False))
if __name__=='__main__':main()
