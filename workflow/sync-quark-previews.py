"""Retrieve a bounded batch of paired preview images through the official CLI.

Run the official Skill installation check first. No PPT files or credentials are
read. The output manifest can be imported and labelled through the workbench.
"""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.template_inventory import quark_identity


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',required=True);parser.add_argument('--session-input',required=True)
    parser.add_argument('--state',default='.aippt/quark-client/preview-sync');parser.add_argument('--limit',type=int,default=20)
    args=parser.parse_args();root=Path(__file__).resolve().parents[1];folder=Path(args.state).resolve();folder.mkdir(parents=True,exist_ok=True)
    if args.limit<1:parser.error('--limit must be positive')
    journal=folder/'state.json';state=json.loads(journal.read_text(encoding='utf-8')) if journal.exists() else {}
    with Path(args.manifest).open(encoding='utf-8-sig') as file:entries=[json.loads(line) for line in file if line.strip()]
    entries=[e for e in entries if e.get('pptRef') and e.get('previewRef','').startswith('quark:')]
    count=0
    for entry in entries:
        fid=entry['previewRef'][6:];key=quark_identity(fid)
        if state.get(key) and Path(state[key]['previewFile']).is_file():continue
        if count>=args.limit:break
        output=folder/'images'/hashlib.sha256(key.encode()).hexdigest()[:16];output.mkdir(parents=True,exist_ok=True)
        result=subprocess.run([sys.executable,'-B','-X','utf8',str(root/'workflow/quark-client.py'),'--session-input',args.session_input,'download','--fid',fid,'--output-dir',str(output)],capture_output=True,timeout=180)
        (output/'command-result.jsonl').write_bytes(result.stdout)
        rows=[json.loads(line) for line in result.stdout.decode('utf-8').splitlines() if line.strip()]
        final=next((r for r in reversed(rows) if r.get('type')=='result'),{})
        if final.get('notice',{}).get('text'):print(final['notice']['text'],flush=True)
        if result.returncode or final.get('code')!=0:raise RuntimeError(final.get('msg','Official client did not return a result'))
        path=final['data'].get('filePath')
        if not path or not Path(path).is_file():raise RuntimeError('Official client did not return an accessible preview')
        state[key]=dict(previewFile=path);temporary=journal.with_suffix('.tmp');temporary.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temporary.replace(journal)
        count+=1;print(json.dumps(dict(previewsRetrieved=count,cachedPreviews=len(state))),flush=True)
    values=[]
    for entry in entries:
        cached=state.get(quark_identity(entry['previewRef'][6:]))
        if cached and Path(cached['previewFile']).is_file():values.append({**entry,**cached})
    with (folder/'manifest.jsonl').open('w',encoding='utf-8',newline='\n') as file:
        for entry in values:file.write(json.dumps(entry,ensure_ascii=False)+'\n')
    print(json.dumps(dict(status='prepared',newPreviews=count,manifestRecords=len(values),pptFilesRead=0)),flush=True)


if __name__=='__main__':main()
