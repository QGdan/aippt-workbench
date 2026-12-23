"""Archive exact duplicate Quark PPTs and their published overview images."""
import json,sqlite3,runpy,time,re
from collections import defaultdict,Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; STORE=ROOT/'.aippt/quark-client'; LOG=STORE/'preview-publications'; MANIFEST=LOG/'archive/dedup-v1.json'; DB=STORE/'template-catalog.sqlite3'
m=runpy.run_path(str(ROOT/'workflow/publish-quark-previews.py')); Client=m['Client']; identity=m['identity']; folder=m['folder']; write_json=m['write_json']; read=m['read']
PROMPT='请你把后续队列里面的重复PPT去除了，这个夸克网盘的模板库还是要重新整理的，之前完成的PPT模板也要进行去重'

def raw(ref): return ref[6:] if isinstance(ref,str) and ref.startswith('quark:') else ref

def main():
 data=read(MANIFEST)
 with sqlite3.connect(DB) as db:
  db.row_factory=sqlite3.Row; snap=data['snapshot'];
  archived={r['resource_id'] for r in db.execute('select resource_id from dedup_exclusions where snapshot=? and archived_path is not null',(snap,))}
  dups=[x for g in data['groupsData'] for x in g['items'] if x.get('duplicateOf') and x['resourceId'] not in archived]
  if not dups:
   print(json.dumps({'archivedResources':len(archived),'newResources':0,'skippedAlreadyArchived':len(archived),'status':'nothing-to-move'},ensure_ascii=False)); return
  client=Client(PROMPT)
  root=m['inventory'](set())[2]; archive=folder(client,'模板重复归档_20261219',root); image_root=folder(client,'重复总览图',archive)
  deck_groups=defaultdict(list); image_groups=defaultdict(list)
  deck_names=Counter(Path((x.get('currentPath') or x['originalPath'])).name.casefold() for x in dups)
  image_names=Counter(Path(x['preview']['path']).name.casefold() for x in dups if x.get('preview'))
  for x in dups:
   h=next(g['sourceHash'] for g in data['groupsData'] if g['canonical']==x.get('duplicateOf') and any(i['resourceId']==x['resourceId'] for i in g['items']))
   deck_name=Path(x.get('currentPath') or x['originalPath']).name
   deck_target=archive
   if deck_names[deck_name.casefold()]>1: deck_target=folder(client,'PPT_冲突_'+h[:12],archive)
   deck_groups[identity(deck_target)].append((raw(x.get('currentRef') or x['pptRef']),deck_name,deck_target,x['resourceId']))
   if x.get('preview'):
    img=x['preview']; img_name=Path(img['path']).name; img_target=image_root
    if image_names[img_name.casefold()]>1: img_target=folder(client,'总览_冲突_'+h[:12],image_root)
    image_groups[identity(img_target)].append((raw(img['ref']),img_name,img_target,x['resourceId']))
  receipt_dir=LOG/('dedup-archive-'+str(time.time_ns()));receipt_dir.mkdir()
  moved=[]
  def move_groups(groups,prefix,base_path):
   for key,items in groups.items():
    for part in range(0,len(items),20):
     chunk=items[part:part+20]
     client.call('move',*[fid for fid,_,_,_ in chunk],'--target-fid',chunk[0][2],receipt=receipt_dir/f'{prefix}-{key[-12:]}-{part}.json')
     moved.extend((rid,base_path+'/'+name, prefix) for _,name,_,rid in chunk)
  move_groups(deck_groups,'ppt','ppt/模板重复归档_20261219')
  move_groups(image_groups,'image','ppt/模板重复归档_20261219/重复总览图')
  db.executemany('update dedup_exclusions set archived_path=coalesce(archived_path,?) where snapshot=? and resource_id=?',[(path,snap,rid) for rid,path,kind in moved]);db.commit()
  data['archivedAt']=time.strftime('%Y-%m-%d %H:%M:%S');data['archiveRoot']='ppt/模板重复归档_20261219';data['imageArchive']='ppt/模板重复归档_20261219/重复总览图';data['archiveReceiptDir']=str(receipt_dir);data['archivedResources']=len(archived)+len(dups);data['newResources']=len(dups);data['skippedAlreadyArchived']=len(archived);data['movedAssets']=len(moved);MANIFEST.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
  print(json.dumps({'archivedResources':len(archived)+len(dups),'newResources':len(dups),'movedAssets':len(moved),'skippedAlreadyArchived':len(archived),'pptGroups':len(deck_groups),'imageGroups':len(image_groups),'archiveRoot':data['archiveRoot'],'receiptDir':str(receipt_dir)},ensure_ascii=False))
if __name__=='__main__':main()
