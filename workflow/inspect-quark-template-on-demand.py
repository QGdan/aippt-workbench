"""按需读取单个夸克 PPTX，生成原生对象适配档案；不会批量取件，也不保留 PPTX。"""
import argparse, hashlib, json, re, sqlite3, subprocess, sys, tempfile, time
from collections import Counter
from pathlib import Path
from pptx import Presentation
ROOT=Path(__file__).resolve().parents[1]
STORE=ROOT/'.aippt/quark-client'; CATALOG=STORE/'template-catalog.sqlite3'; OUT=ROOT/'.aippt/template-packs/native-adaptation'
SCHEMA="""
CREATE TABLE IF NOT EXISTS native_adaptation_runs(run_id TEXT PRIMARY KEY,snapshot INTEGER NOT NULL,started_at TEXT NOT NULL,updated_at TEXT NOT NULL,status TEXT NOT NULL,planned INTEGER NOT NULL,completed INTEGER NOT NULL DEFAULT 0,failed INTEGER NOT NULL DEFAULT 0,skipped INTEGER NOT NULL DEFAULT 0,source_bytes INTEGER NOT NULL DEFAULT 0,error TEXT);
CREATE TABLE IF NOT EXISTS native_adaptation_profiles(snapshot INTEGER NOT NULL,resource_id TEXT NOT NULL,run_id TEXT NOT NULL,source_sha256 TEXT NOT NULL,source_bytes INTEGER NOT NULL,extension TEXT NOT NULL,slide_count INTEGER NOT NULL,width_pt REAL NOT NULL,height_pt REAL NOT NULL,fonts TEXT NOT NULL,summary TEXT NOT NULL,profile_json TEXT NOT NULL,status TEXT NOT NULL,updated_at TEXT NOT NULL,error TEXT,PRIMARY KEY(snapshot,resource_id));
CREATE TABLE IF NOT EXISTS native_adaptation_pages(snapshot INTEGER NOT NULL,resource_id TEXT NOT NULL,page INTEGER NOT NULL,slide_id INTEGER NOT NULL,role TEXT NOT NULL,object_count INTEGER NOT NULL,text_count INTEGER NOT NULL,picture_count INTEGER NOT NULL,table_count INTEGER NOT NULL,chart_count INTEGER NOT NULL,placeholder_count INTEGER NOT NULL,editable_text_count INTEGER NOT NULL,candidate_picture_slots INTEGER NOT NULL,candidate_text_slots INTEGER NOT NULL,fonts TEXT NOT NULL,profile_json TEXT NOT NULL,PRIMARY KEY(snapshot,resource_id,page));
"""
def now():return time.strftime('%Y-%m-%d %H:%M:%S')
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()
def kind(shape):
 try:return shape.shape_type.name
 except Exception:return str(shape.shape_type)
def fonts(shape):
 out=set()
 def scan(tf):
  if not tf:return
  for p in tf.paragraphs:
   for r in p.runs:
    if r.font.name:out.add(r.font.name)
 if getattr(shape,'has_text_frame',False):scan(shape.text_frame)
 if getattr(shape,'has_table',False):
  for row in shape.table.rows:
   for cell in row.cells:scan(cell.text_frame)
 return sorted(out)
def walk(shapes,prefix=()):
 for i,s in enumerate(shapes):
  path=prefix+(i,);yield s,path
  if kind(s)=='GROUP':yield from walk(s.shapes,path)
def infer(page,c,title):
 if page==1:return 'cover'
 if c['chart'] and c['text']>=2:return 'chart-or-data'
 if c['table']:return 'table-or-matrix'
 if c['picture'] and c['text']>=3:return 'image-and-text'
 if c['text']>=6:return 'text-structure'
 if title and len(title)<=12:return 'section-or-cover'
 return 'general-native'
def inspect(path):
 prs=Presentation(str(path)); pages=[];all_fonts=set()
 for pn,slide in enumerate(prs.slides,1):
  objs=[]
  for shape,sp in walk(slide.shapes):
   text=(shape.text or '').strip() if getattr(shape,'has_text_frame',False) else ''
   k=kind(shape); box=None
   try:box=[round(shape.left/914400*72,2),round(shape.top/914400*72,2),round(shape.width/914400*72,2),round(shape.height/914400*72,2)]
   except Exception:pass
   fs=fonts(shape);all_fonts.update(fs)
   objs.append(dict(path='/'.join(map(str,sp)),shapeId=getattr(shape,'shape_id',None),name=getattr(shape,'name',''),kind=k,boxPt=box,text=text[:500],textCharacters=len(text),fonts=fs,hasText=bool(text),hasPicture=k in ('PICTURE','LINKED_PICTURE'),hasTable=bool(getattr(shape,'has_table',False)),hasChart=bool(getattr(shape,'has_chart',False)),placeholder=bool(getattr(shape,'is_placeholder',False))))
  c=Counter(object=len(objs),text=sum(o['hasText'] for o in objs),picture=sum(o['hasPicture'] for o in objs),table=sum(o['hasTable'] for o in objs),chart=sum(o['hasChart'] for o in objs),placeholder=sum(o['placeholder'] for o in objs)); title=next((o['text'] for o in objs if o['hasText'] and len(o['text'])<=80),'')
  pages.append(dict(page=pn,slideId=slide.slide_id,role=infer(pn,c,title),objectCount=c['object'],textCount=c['text'],pictureCount=c['picture'],tableCount=c['table'],chartCount=c['chart'],placeholderCount=c['placeholder'],editableTextCount=sum(o['hasText'] and not o['placeholder'] for o in objs),candidatePictureSlots=sum(o['hasPicture'] for o in objs),candidateTextSlots=sum(o['hasText'] and not o['placeholder'] for o in objs),fonts=sorted({f for o in objs for f in o['fonts']}),objects=objs))
 return dict(slideCount=len(pages),widthPt=round(prs.slide_width/914400*72,2),heightPt=round(prs.slide_height/914400*72,2),fonts=sorted(all_fonts),pages=pages,summary=dict(totalObjects=sum(p['objectCount'] for p in pages),textObjects=sum(p['textCount'] for p in pages),pictureObjects=sum(p['pictureCount'] for p in pages),tablePages=sum(bool(p['tableCount']) for p in pages),chartPages=sum(bool(p['chartCount']) for p in pages)))
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--code',required=True,type=str.upper);ap.add_argument('--run',action='store_true');ap.add_argument('--session-input',default='平台按需读取用户选中的夸克模板并建立适配档案');a=ap.parse_args()
 if not a.run:raise SystemExit('按需命令必须显式传入 --run；不会批量读取')
 sys.path.insert(0,str(ROOT/'app/src'))
 from pptflow.quark_runtime import resolve_candidate
 try:
  snapshot,item,expected=resolve_candidate(a.code)
 except ValueError as exc:
  raise SystemExit(str(exc)) from exc
 OUT.mkdir(parents=True,exist_ok=True); run_id=time.strftime('%Y%m%d-%H%M%S')+'-'+hashlib.sha1(str(time.time_ns()).encode()).hexdigest()[:8]
 with sqlite3.connect(CATALOG) as db:
  db.executescript(SCHEMA);db.execute('insert into native_adaptation_runs values(?,?,?,?,?,?,?,?,?,?,?)',(run_id,snapshot,now(),now(),'running',1,0,0,0,0,None));db.commit()
  row=db.execute('''select coalesce(a.ref,r.ppt_ref),v.source_hash,v.page_count
     from originals r join rendered_overviews v using(snapshot,resource_id)
     left join archive_locations a on a.snapshot=r.snapshot and a.asset_id=r.resource_id
     where r.snapshot=? and r.resource_id=?''',(snapshot,item['resourceId'])).fetchone()
  try:
   if not row or not row[0] or not row[1] or (expected and expected!=row[1]):
    raise ValueError('正式编号、原件版本或总览记录不匹配')
   with tempfile.TemporaryDirectory(prefix='quark-native-on-demand-',dir=STORE) as td:
    dest=Path(td); out=dest/'source';out.mkdir();cmd=[sys.executable,'-B','-X','utf8',str(ROOT/'workflow/quark-client.py'),'--session-input',a.session_input,'download','--fid',row[0][6:] if str(row[0]).startswith('quark:') else row[0],'--output-dir',str(out)];proc=subprocess.run(cmd,cwd=ROOT,capture_output=True,timeout=300);events=[json.loads(x) for x in proc.stdout.decode('utf8','replace').splitlines() if x.strip() and x.lstrip().startswith('{')];result=next((x for x in reversed(events) if x.get('type')=='result'),{});notice=(result.get('notice') or {}).get('text');
    if notice:print(notice)
    if proc.returncode or result.get('code')!=0:raise RuntimeError(result.get('msg') or '夸克读取失败')
    source=(out/(result.get('data') or {}).get('filePath','')).resolve()
    if not source.is_relative_to(out.resolve()) or not source.is_file() or source.stat().st_size!=item['bytes'] or digest(source)!=row[1]:
     raise RuntimeError('原件与保留版本的大小或 SHA-256 不一致')
    profile=inspect(source)
    if profile['slideCount']!=row[2]:raise RuntimeError('原件页数与正式总览不一致')
    fj=json.dumps(profile,ensure_ascii=False,separators=(',',':'));db.execute('insert or replace into native_adaptation_profiles values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(snapshot,item['resourceId'],run_id,row[1],item['bytes'],item['extension'],profile['slideCount'],profile['widthPt'],profile['heightPt'],json.dumps(profile['fonts'],ensure_ascii=False),json.dumps(profile['summary'],ensure_ascii=False),fj,'inventory-ready',now(),None));db.execute('delete from native_adaptation_pages where snapshot=? and resource_id=?',(snapshot,item['resourceId']))
    for page in profile['pages']:db.execute('insert into native_adaptation_pages values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(snapshot,item['resourceId'],page['page'],page['slideId'],page['role'],page['objectCount'],page['textCount'],page['pictureCount'],page['tableCount'],page['chartCount'],page['placeholderCount'],page['editableTextCount'],page['candidatePictureSlots'],page['candidateTextSlots'],json.dumps(page['fonts'],ensure_ascii=False),json.dumps(page,separators=(',',':'),ensure_ascii=False)))
    db.execute('update native_adaptation_runs set status=?,completed=1,source_bytes=?,updated_at=? where run_id=?',('completed',item['bytes'],now(),run_id));db.commit();print(json.dumps({'status':'completed','code':item['code'],'requestedCode':a.code,'slides':profile['slideCount'],'sourceRetained':False,'profileStored':True},ensure_ascii=False))
  except Exception as exc:
   db.execute('update native_adaptation_runs set status=?,failed=1,error=?,updated_at=? where run_id=?',('failed',str(exc)[:1200],now(),run_id));db.commit();raise
if __name__=='__main__':main()
