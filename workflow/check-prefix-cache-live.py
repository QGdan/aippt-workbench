"""Small interleaved cache-layout experiment using only workbench in-memory models."""
import argparse,json,time,urllib.request
from pathlib import Path
from uuid import uuid4
import statistics


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin',default='http://127.0.0.1:8080')
    parser.add_argument('--project',default='/p/ba445cc28f7d4a7fa416b9640c97cd28/')
    parser.add_argument('--run',default='7d9e8aae906b46998d4328fb9f090ecd')
    parser.add_argument('--rounds',type=int,default=3,choices=range(2,7))
    parser.add_argument('--directory',default='experiments/prefix-cache-20261203')
    args=parser.parse_args();folder=Path(args.directory);folder.mkdir(parents=True,exist_ok=True)
    journal_file=folder/'journal.json'
    layouts=('legacy','ordered','segmented','native-tools')
    journal=json.loads(journal_file.read_text(encoding='utf-8')) if journal_file.exists() else dict(
        sourceRunId=args.run,project=args.project,rounds=args.rounds,groups={k:uuid4().hex[:16] for k in layouts},results={},credentialFilesRead=False)
    assert (journal['sourceRunId'],journal['project'],journal['rounds'])==(args.run,args.project,args.rounds)
    def save():journal_file.write_text(json.dumps(journal,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    def req(path,body=None):
        request=urllib.request.Request(args.origin.rstrip('/')+path,data=json.dumps(body).encode() if body is not None else None,
            headers={'Content-Type':'application/json','X-Pptflow':'workbench'})
        with urllib.request.urlopen(request,timeout=180) as response:return json.load(response)
    settings=req('/api/settings');assert settings['mainModel']['ready']
    journal.setdefault('model',settings['mainModel']['model']);assert journal['model']==settings['mainModel']['model'];save()
    for sample in range(args.rounds):
        for layout in layouts:
            ident=f'{layout}-{sample}'
            if ident not in journal['results']:
                result=req(args.project+'api/model-diagnostics',dict(variant='cache-layout',runId=args.run,
                    layout=layout,group=journal['groups'][layout],sample=sample))
                journal['results'][ident]=result;save()
            result=journal['results'][ident]
            print(json.dumps({k:result.get(k) for k in ('layout','sample','status','cache','elapsedSeconds','firstEventSeconds')},ensure_ascii=False),flush=True)
            assert result['status']=='passed',result
    summary=dict(model=journal['model'],rounds=args.rounds,sourceRunId=args.run,credentialFilesRead=False,
        limits=['small interleaved experiment, not a statistical benchmark','sample 0 is warmup; later codes change',
                'provider cache fields may be absent; missing is unknown','native-tools changes protocol as well as layout'],layouts={})
    references={r['sharedReferenceSha256'] for r in journal['results'].values()};assert len(references)==1
    for layout in layouts:
        rows=[journal['results'][f'{layout}-{n}'] for n in range(args.rounds)]
        warm=rows[1:];inputs=sum((r['cache'].get('inputTokens') or 0) for r in warm)
        cached=sum((r['cache'].get('cachedInputTokens') or 0) for r in warm)
        reported=[r for r in warm if r['cache']['cacheFieldPresent']]
        summary['layouts'][layout]=dict(requests=len(rows),warmup=rows[0],warmRequests=len(warm),
            warmInputTokens=inputs,knownWarmCachedTokens=cached,
            warmCacheFieldsReported=len(reported),warmCacheFieldsMissing=len(warm)-len(reported),
            knownMinimumWarmHitRate=round(cached/inputs,6) if inputs else None,
            warmMedianSeconds=round(statistics.median(r['elapsedSeconds'] for r in warm),3),
            warmMedianFirstEventSeconds=round(statistics.median(r['firstEventSeconds'] for r in warm if r.get('firstEventSeconds') is not None),3) if any(r.get('firstEventSeconds') is not None for r in warm) else None,
            totalReturnedTokens=sum((r.get('usage') or {}).get('total_tokens',0) for r in rows))
    (folder/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
