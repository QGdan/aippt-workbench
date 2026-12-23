"""逐份导出演示文稿预览。默认只列计划，--run 后以大封面和等宽内页生成长图。"""
import argparse
from contextlib import closing, contextmanager
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from urllib.parse import quote
from uuid import uuid4

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.agent.mutation import FileLease, office_write, EnvironmentBusy
from pptflow.runtime import write_bytes, write_json
from pptflow.template_library import pack_folder, public_folder
from pptflow.template_overview import register

WORKER=Path(__file__).with_name('render-preview-pages.ps1')
DEFAULT=ROOT/'.aippt/quark-client/exported-previews'
CACHE=ROOT/'tmp/ppt-overview-cache'
REVISION=1
MAX_SOURCE_BYTES=50_000_000
EXCLUDED_LABELS = ('快闪', '轮播', '动态')


def deferred_reason(size, origin, tags):
    """Use original names and explicit tags only. Generated categories can include unrelated decks."""
    if size is None:
        raise ValueError('清单缺少原件大小')
    if size > MAX_SOURCE_BYTES:
        return 'large'
    labels=json.loads(tags or '[]') if isinstance(tags,str) else (tags or [])
    for label in EXCLUDED_LABELS:
        if label in (origin or '') or label in labels:
            return label
    return ''


def digest(file):
    with file.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


def clear_work(path):
    # Only this program's UUID directories with our own marker are disposable.
    if (path.parent!=CACHE or path.resolve()!=path or CACHE.resolve()!=CACHE or
        not re.fullmatch('[a-f0-9]{32}',path.name) or path.is_junction() or path.is_symlink()):
        raise ValueError('临时路径不在本任务目录内')
    marker=path/'.owner'
    if not marker.is_file() or marker.is_symlink() or marker.read_text('ascii')!=path.name:
        raise ValueError('临时目录归属不明，已保留')
    for entry in path.rglob('*'):
        if entry.is_symlink() or entry.is_junction() or not entry.resolve().is_relative_to(path):
            raise ValueError('临时目录存在外部链接，已保留')
    # Office can keep diagnostics locked briefly after releasing the presentation.
    # Keep the ownership marker until all children are gone, so resuming is safe.
    for child in sorted(path.iterdir(), key=lambda entry: entry.name=='Diagnostics'):
        if child==marker:continue
        for delay in (0,.25,.5,1,2,4):
            if delay:time.sleep(delay)
            try:
                if child.is_dir():shutil.rmtree(child)
                else:child.unlink(missing_ok=True)
                break
            except OSError as exc:
                if getattr(exc,'winerror',0) not in (5,32,145):raise
        else:
            print('Office 临时文件尚占用，稍后清理',path.name,flush=True)
            return
    marker.unlink()
    path.rmdir()


@contextmanager
def staging():
    path=CACHE/uuid4().hex
    if CACHE.resolve()!=CACHE:
        raise ValueError('临时目录不能使用重定向路径')
    path.mkdir(parents=True)
    (path/'.owner').write_text(path.name,'ascii')
    try:
        yield path
    finally:
        clear_work(path)
        if not any(CACHE.iterdir()):
            CACHE.rmdir()


def cleanup_pending():
    if not CACHE.is_dir():return
    if CACHE.resolve()!=CACHE:raise ValueError('临时目录指向其他位置，已停止')
    for old in CACHE.iterdir():
        if old.is_dir() and re.fullmatch('[a-f0-9]{32}',old.name) and (old/'.owner').is_file():clear_work(old)
    if not any(CACHE.iterdir()):CACHE.rmdir()


def pack_input(key):
    folder=pack_folder(key)
    meta=json.loads((folder/'pack.json').read_text('utf8'))
    src=(folder/meta['nativePptx']).resolve()
    if src.suffix.lower() not in ('.ppt','.pptx') or not src.is_relative_to(folder.resolve()) or digest(src)!=meta['provenance']['sourceSha256']:
        raise ValueError('原件与制作包声明不符')
    return dict(key=key,title=meta['title'],source=src,size=src.stat().st_size)


def sources(args):
    if args.pack:
        yield pack_input(args.pack)
    elif args.local:
        folder=args.local.resolve()
        if not folder.exists():
            raise ValueError('未找到本机文件或目录')
        for file in ([folder] if folder.is_file() else sorted(folder.rglob('*'))):
            if not file.is_file() or file.suffix.lower() not in ('.ppt','.pptx') or file.name.startswith('~$'):
                continue
            if file.is_symlink() or not file.resolve().is_relative_to(folder) or CACHE in file.parents:
                continue
            key=sha256(str(file).casefold().encode()).hexdigest()[:14]
            yield dict(key=key,title=file.stem,source=file,size=file.stat().st_size)
    else:
        dbfile=ROOT/'.aippt/quark-client/template-catalog.sqlite3'
        with closing(sqlite3.connect(dbfile.as_uri()+'?mode=ro',uri=True)) as db:
            from pptflow.template_review import decisions, selected
            from pptflow.quark_gallery import published_images
            published = published_images(db)
            reviews=decisions(db)
            errors=dbfile.parent/'preview-publications/source-errors.json'
            failed=json.loads(errors.read_text('utf8')) if errors.is_file() else {}
            rows=db.execute('''SELECT r.resource_id,coalesce(a.ref,r.ppt_ref),o.suggested,r.bytes,r.updated_ms,
                r.cloud_hash,o.status,coalesce(a.path,o.path),o.snapshot,o.path,o.tags
                FROM organization o JOIN originals r USING(snapshot,resource_id)
                LEFT JOIN archive_locations a ON a.snapshot=o.snapshot AND a.asset_id=o.resource_id
                WHERE o.snapshot=(SELECT max(snapshot) FROM organization) ORDER BY r.resource_id''')
            for rid,ref,name,size,stamp,cloud,status,path,snap,origin,tags in rows:
                code='Q'+rid[:10].upper()
                if args.code and code not in args.code:continue
                if deferred_reason(size,origin,tags):continue
                if failed.get(rid,{}).get('version',[])[:2]==[snap,size]:continue
                if rid in published and args.quark!='all':continue
                if args.quark=='missing' and (status!='未找到配图' or selected(reviews.get(rid,()))):continue
                if args.quark=='unpaired' and (status=='已关联' or selected(reviews.get(rid,()))):continue
                if args.quark=='review' and (not any(c['decision'] in ('open','stale') for c in reviews.get(rid,())) or selected(reviews[rid])):continue
                if not ref.startswith('quark:') or Path(path).suffix.lower() not in ('.ppt','.pptx'):
                    raise ValueError('原件引用或格式无效')
                yield dict(key=code,title=Path(name).stem,ref=ref[6:],size=size,
                           version=[rid,size,stamp,cloud,snap if not (stamp or cloud) else None],name=Path(path).name)


def download(item,work,session_input):
    folder=work/'source'
    folder.mkdir()
    proc=subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'workflow/quark-client.py'),
        '--session-input',session_input,'download','--fid',item['ref'],'--output-dir',str(folder)],
        capture_output=True)
    results=[json.loads(line) for line in proc.stdout.decode('utf8').splitlines() if line.strip()]
    final=next((r for r in reversed(results) if r.get('type')=='result'),{})
    notice=(final.get('notice') or {}).get('text')
    if notice:print(notice,flush=True)
    if proc.returncode or final.get('code')!=0:
        raise RuntimeError('夸克下载失败，未自动重试。'+str(final.get('msg','未返回下载回执')))
    src=Path(final['data']['filePath']).resolve()
    if src.parent!=folder or src.name!=item['name'] or src.stat().st_size!=item['size']:
        raise ValueError('原件名称、位置或大小与清单不一致，请刷新清单')
    return src


@office_write
def render(source,work,width,page):
    cmd=['pwsh','-NoProfile','-File',str(WORKER),'-InputPptx',str(source),'-OutputFolder',str(work),
         '-Page',str(page),'-Width',str(width)]
    proc=subprocess.run(cmd,capture_output=True,encoding='utf8',errors='replace',
                        env={**os.environ,'TEMP':str(work),'TMP':str(work)})
    if proc.returncode:
        error=proc.stderr.strip() or 'PowerPoint 导出失败'
        if 'OFFICE_BUSY' in error or '已有 PowerPoint' in error or '现有演示文稿' in error:
            raise EnvironmentBusy('请关闭已有 PowerPoint 窗口后继续。')
        raise ValueError(error[-600:])
    rows=[json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    if not rows or [r['page'] for r in rows]!=([page] if page else list(range(1,rows[0]['slideCount']+1))):
        raise ValueError('导出页号不完整')
    return rows


def layout(count,ratio,columns,width,cover=True):
    gap=16
    margin=24
    page_w=(width-gap*(columns-1))//columns
    width=page_w*columns+gap*(columns-1)
    cover_h=round(width/ratio)
    page_h=round(page_w/ratio)
    boxes=[[margin,margin,width,cover_h]] if cover else []
    top=margin+cover_h+gap if cover else margin
    for i in range(count-int(cover)):
        row,col=divmod(i,columns)
        boxes.append([margin+col*(page_w+gap),top+row*(page_h+gap),page_w,page_h])
    return (width+2*margin,boxes[-1][1]+boxes[-1][3]+margin),boxes


def overview(paths,columns,width,out,cover=True):
    with Image.open(paths[0]) as first:
        ratio=first.width/first.height
    size,boxes=layout(len(paths),ratio,columns,width,cover)
    if size[1]>60000 or size[0]*size[1]>80000000:
        raise ValueError('单张总览过长，请按更小的页组导出')
    canvas=Image.new('RGB',size,'#f1f3f6')
    for path,(x,y,w,h) in zip(paths,boxes):
        with Image.open(path) as image:
            tile=image.convert('RGB')
            tile.thumbnail((w,h),Image.Resampling.LANCZOS)
            canvas.paste(tile,(x+(w-tile.width)//2,y+(h-tile.height)//2))
    canvas.save(out,'JPEG',quality=92,subsampling=0,optimize=True)
    return dict(file=out.name,width=size[0],height=size[1],boxes=boxes,bytes=out.stat().st_size,sha256=digest(out))


def viewer(folder,record,pack=None):
    if not any('boxes' in f for f in record['files']):return
    originals={}
    published=public_folder(pack) if pack else None
    if published and (published/'template.pptx').is_file() and digest(published/'template.pptx')==record['sourceSha256']:
        for row in record['slides']:
            source=published/f"{row['page']:02d}.jpg"
            if not source.is_file():continue
            with Image.open(source) as img:
                try:relative=quote(Path(os.path.relpath(source,folder)).as_posix())
                except ValueError:continue
                originals[row['page']]=dict(file=relative,width=img.width,height=img.height,label='复用同一原件已有的 PowerPoint 页图')
    for row in record['slides']:
        filename=f"page-{row['page']:04d}.jpg"
        if any(f['file']==filename for f in record['files']):
            originals[row['page']]=dict(file=filename,width=row['width'],height=row['height'],label='本次 PowerPoint 导图')
    template=Path(__file__).with_name('overview-viewer.html').read_text('utf8')
    payload=json.dumps(dict(record,originals=originals,sample=9 if pack=='blue-gold-sail' else None),ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    html=template.replace('/*PAYLOAD*/{}',payload)
    output=folder/'index.html'
    if not output.is_file() or output.read_text('utf8')!=html:
        write_bytes(output,html.encode('utf8'))


def valid(folder,record):
    if not isinstance(record.get('files'),list) or not record.get('slides'):return False
    for file in record['files']:
        path=folder/file['file']
        if path.parent!=folder or path.is_symlink() or not path.is_file() or digest(path)!=file['sha256']:
            return False
    return bool(record['files'])


def output_info(item,args):
    mode='all' if args.all_pages else 'p'+str(args.page) if args.page else 'overview'
    identity=item.get('version') or digest(item['source'])
    stamp=sha256(json.dumps([REVISION,identity,mode,args.width,args.columns,args.all_pages],sort_keys=True).encode()).hexdigest()[:16]
    folder=args.output.resolve()/item['key']/stamp
    if not folder.resolve().is_relative_to(args.output.resolve()):raise ValueError('导出路径指向其他目录')
    receipt=folder/'manifest.json'
    if receipt.is_file():
        try:previous=json.loads(receipt.read_text('utf8'))
        except (ValueError,OSError):previous={}
        if previous.get('stamp')==stamp and valid(folder,previous) and (not item.get('version') or previous.get('sourceVersion')==item['version']):
            viewer(folder,previous,args.pack)
            return folder,stamp,True
    return folder,stamp,False


def finish_export(item,args,folder,stamp,work,rows,before):
    if not rows or [r['page'] for r in rows]!=([args.page] if args.page else list(range(1,rows[0]['slideCount']+1))):
        raise ValueError('导出页号不完整')
    paths=[]
    for r in rows:
        path=work/f"page-{r['page']:04d}.jpg"
        with Image.open(path) as image:
            if image.size!=(r['width'],r['height']):raise ValueError('页图尺寸异常')
            image.verify()
        paths.append(path)
    files=[]
    if not args.page:
        ratio=rows[0]['width']/rows[0]['height']
        max_height=min(60000,80000000//(args.width+48))
        capacity=max(1,int((max_height-48-args.width/ratio)/(args.width/args.columns/ratio+16)))
        first_capacity=1+capacity*args.columns
        start=0
        while start<len(paths):
            count=first_capacity if start==0 else capacity*args.columns
            subset=paths[start:start+count]
            name='overview.jpg' if len(paths)<=first_capacity else f'overview-{len(files)+1:03d}.jpg'
            sheet=overview(subset,args.columns,args.width,work/name,cover=start==0)
            sheet['firstPage']=start+1
            files.append(sheet)
            start+=len(subset)
    if args.page or args.all_pages:
        for path in paths:files.append(dict(file=path.name,bytes=path.stat().st_size,sha256=digest(path)))
    result=dict(stamp=stamp,key=item['key'],title=item['title'],sourceSha256=before,sourceBytes=item['size'],sourceVersion=item.get('version'),
                renderer='PowerPoint',slides=rows,columns=args.columns,files=files,
                pageBytes=sum(p.stat().st_size for p in paths))
    for entry in files:
        write_bytes(folder/entry['file'],(work/entry['file']).read_bytes())
    viewer(folder,result,args.pack)
    write_json(folder/'manifest.json',result)
    return 'completed',folder


def export(item,args):
    identity=item.get('version') or digest(item['source'])
    folder,stamp,reuse=output_info(item,args)
    if reuse:return 'skipped',folder
    with staging() as work:
        src=item['source'] if 'source' in item else download(item,work,args.session_input)
        before=digest(src)
        if 'ref' not in item and before!=identity:raise ValueError('原件发生变化')
        if item.get('inputHash') and before!=item['inputHash']:raise ValueError('客户端原件与交接记录不一致')
        rows=render(src,work,args.width,args.page or 0)
        if digest(src)!=before:raise ValueError('导图期间源文件发生变化')
        return finish_export(item,args,folder,stamp,work,rows,before)


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--pack',help='单个本机原版包 ID')
    source.add_argument('--local',type=Path,help='一个 PPT/PPTX 或本机根目录，含子目录')
    source.add_argument('--quark',choices=['pending','missing','review','unpaired','all'],help='pending 为待同步原件，missing 为缺图，unpaired 含待核对候选')
    p.add_argument('--code',action='append',type=str.upper,help='限制到给定的图库编号，可重复指定')
    p.add_argument('--session-input',help='夸克模式的用户原始请求')
    p.add_argument('--output',type=Path,default=DEFAULT)
    p.add_argument('--width',type=int,default=2048,choices=range(480,4097),metavar='480..4096')
    p.add_argument('--columns',type=int,choices=(2,3,4),default=3)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--page',type=int,help='只保留指定原页，例如 --page 1 仅导出封面')
    mode.add_argument('--all-pages',action='store_true',help='保留全部单页图和长图')
    p.add_argument('--register',action='store_true',help='将完整总览作为工作台主预览，保留旧配图')
    p.add_argument('--run',action='store_true',help='实际读取并导出，否则仅显示范围')
    return p


def main():
    p=parser();args=p.parse_args()
    if args.page is not None and args.page<1:p.error('页号从 1 开始')
    if args.register and (args.page or args.local or args.output.resolve()!=DEFAULT.resolve()):p.error('登记需要 --pack 或 --quark 的完整总览及默认输出位置')
    if args.code and not args.quark:p.error('--code 仅用于夸克清单')
    if args.run and args.quark and not args.session_input:p.error('执行夸克下载时请提供 --session-input')
    items=list(sources(args))
    if len(set(v['key'] for v in items))!=len(items):p.error('编号重复，未开始导出')
    if args.code and set(args.code)!={i['key'] for i in items}:p.error('编号不在选定范围内')
    print(json.dumps(dict(decks=len(items),sourceBytes=sum(i['size'] or 0 for i in items),
        mode='run' if args.run else 'plan',columns=args.columns,page=args.page,output=str(args.output)),ensure_ascii=False),flush=True)
    if not args.run:return 0
    if not items:p.error('没有找到演示文稿')
    if args.output.resolve().is_relative_to(CACHE):p.error('成品不能放在临时目录中')
    failed=0
    with FileLease(ROOT/'tmp/ppt-overview.lock'):
        cleanup_pending()
        for i,item in enumerate(items,1):
            try:
                status,folder=export(item,args)
                if args.register:
                    version=item.get('version')
                    register(DEFAULT.parent,folder,resource=version[0] if version else None,version=version)
                    status+=' + registered'
                print(f"[{i}/{len(items)}] {status} {folder}",flush=True)
            except (ValueError,RuntimeError,OSError,KeyError,subprocess.SubprocessError) as exc:
                failed+=1
                error=str(exc)
                if item.get('ref'):error=error.replace(item['ref'],'[private]')
                args.output.mkdir(parents=True,exist_ok=True)
                with (args.output/'failures.jsonl').open('a',encoding='utf8') as log:
                    log.write(json.dumps(dict(key=item['key'],title=item['title'],error=error),ensure_ascii=False)+'\n')
                print(f"[{i}/{len(items)}] failed {item['key']} {error}",file=sys.stderr,flush=True)
                if isinstance(exc,EnvironmentBusy) or 'ref' in item:break
    return int(bool(failed))


if __name__=='__main__':sys.exit(main())
