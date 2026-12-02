"""Resume a read-only directory inventory using the separately installed official CLI.

Run the official Skill's installation check first. This script reads names and
metadata only; it never retrieves PPT or preview contents and never reads tokens.
"""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.template_inventory import quark_inventory,pair_inventory,quark_identity as identity


def rows(path):
    with Path(path).open(encoding='utf-8-sig') as file:
        return [json.loads(line) for line in file if line.strip()]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed-artifact',required=True,help='Full official browse artifact for the confirmed library root')
    parser.add_argument('--reuse-artifact',action='append',default=[],help='Already obtained complete child-directory artifact')
    parser.add_argument('--state',default='.aippt/quark-client/template-inventory')
    parser.add_argument('--session-input',required=True)
    parser.add_argument('--max-folders',type=int,default=25,help='Folders per invocation; rerun to continue')
    args=parser.parse_args();root=Path(__file__).resolve().parents[1]
    folder=Path(args.state).resolve();folder.mkdir(parents=True,exist_ok=True);state_file=folder/'state.json'
    seed=str(Path(args.seed_artifact).resolve())
    state=json.loads(state_file.read_text(encoding='utf-8')) if state_file.exists() else dict(seed=seed,pending=[],completed={},entries=[])
    if state['seed']!=seed:raise ValueError('This state belongs to another library; use a separate --state')
    def save():
        temporary=state_file.with_suffix('.tmp');temporary.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temporary.replace(state_file)
    def add(items,path,label):
        for item in items:
            if not item.get('fid'):continue
            key=identity(item['fid'])
            if str(item.get('file_type'))=='0' or item.get('category')==0:
                if key not in state['completed'] and not any(identity(p['fid'])==key for p in state['pending']):
                    state['pending'].append(dict(fid=item['fid'],name=label+'/'+item.get('filename','')))
        state['entries']+=list(pair_inventory(quark_inventory(items)))
    if not state.get('initialized'):
        add(rows(seed),seed,'ppt');state['initialized']=True;save()
    # Only reuse artifacts whose parent is in the scoped traversal queue.
    reused={}
    for file in args.reuse_artifact:
        values=rows(file)
        parents={identity(str(v.get('parent_fid',''))) for v in values}
        if len(parents)==1:reused[next(iter(parents))]=(str(Path(file).resolve()),values)
    done=0
    while state['pending'] and done<args.max_folders:
        current=state['pending'][0];key=identity(current['fid'])
        if key in reused:path,items=reused[key]
        else:
            task=folder/hashlib.sha256(key.encode()).hexdigest()[:16];task.mkdir(exist_ok=True)
            result=subprocess.run([sys.executable,'-B','-X','utf8',str(root/'workflow/quark-client.py'),'--session-input',args.session_input,'browse','--parent-fid',current['fid'],'--all','--task-dir',str(task)],capture_output=True,timeout=180)
            (task/'command-result.jsonl').write_bytes(result.stdout)
            output=[json.loads(line) for line in result.stdout.decode('utf-8').splitlines() if line.strip()]
            final=next((v for v in reversed(output) if v.get('type')=='result'),{})
            notice=final.get('notice',{}).get('text')
            if notice:print(notice,flush=True)
            if result.returncode or final.get('code')!=0:raise RuntimeError(final.get('msg','Official client did not return a result; saved queue can resume'))
            if final['data'].get('hasMore'):raise RuntimeError('Incomplete directory artifact; queue retained')
            path=final['data']['file_path'];items=rows(path)
        state['completed'][key]=dict(name=current['name'],artifact=path,count=len(items))
        state['pending'].pop(0);add(items,path,current['name']);save();done+=1
        print(json.dumps(dict(scannedFolders=len(state['completed']),pendingFolders=len(state['pending']),previews=len(state['entries']),paired=sum(bool(e['pptRef']) for e in state['entries'])),ensure_ascii=False),flush=True)
    manifest=folder/'manifest.jsonl'
    with manifest.open('w',encoding='utf-8',newline='\n') as file:
        for entry in state['entries']:file.write(json.dumps(entry,ensure_ascii=False)+'\n')
    summary=dict(status='partial' if state['pending'] else 'completed',scannedFolders=len(state['completed']),pendingFolders=len(state['pending']),previews=len(state['entries']),paired=sum(bool(e['pptRef']) for e in state['entries']),pptFilesRead=0,previewFilesRead=0)
    (folder/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8');print(json.dumps(summary),flush=True)


if __name__=='__main__':main()
