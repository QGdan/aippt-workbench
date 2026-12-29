"""First-draft worker inputs and chart data held until the single Office import."""
from ..runtime import read_json,write_json


def permitted(row,sources):
    refs=row.get('sourceRefs')
    return bool(refs) and all(r['sourceId'] in sources for r in refs)


def project_view(spec,scope):
    sources=set(scope['sources']);assets=set(scope['assets'])
    return dict(sources=[s for s in spec.get('sources',[]) if s['sourceId'] in sources],
                documents=[d for d in spec.get('documents',[]) if d['sourceId'] in sources],
                datasets=[d for d in spec.get('datasets',[]) if permitted(d,sources)],
                assetManifest=dict(assets=[a for a in spec.get('assetManifest',{}).get('assets',[])
                                           if a['assetId'] in assets and a.get('sourceId') in sources]),
                deck=dict(canvas=spec.get('deck',{}).get('canvas'),slides=[]))


def merge_data(base,extra):
    rows={d['datasetId']:d for d in base}
    for row in extra:
        if rows.setdefault(row['datasetId'],row)!=row:raise ValueError('同一数据集标识对应不同内容，未发布')
    return list(rows.values())


def staged(path):
    file=path/'datasets.json'
    return read_json(file) if file.is_file() else []


def save_mapping(ctx,rows):
    scope=ctx.metadata['workerScope']
    if not all(permitted(d,scope['sources']) for d in rows):raise ValueError('映射来源不属于本章')
    folder=ctx.folder/scope['id']
    write_json(folder/'datasets.json',merge_data(staged(folder),rows))


def collect(folder,orders,spec):
    result=[]
    for order in orders:
        src=folder/order['id'];sources=set(order['sources'])
        available={d['datasetId']:d for d in merge_data(spec['datasets'],staged(src)) if permitted(d,sources)}
        for sid in order['pages']:
            file=src/'pages'/sid/'authored.json'
            if not file.exists():continue
            for obj in read_json(file).get('nativeObjects',[]):
                if key:=obj.get('dataRef'):
                    if key not in available:raise ValueError('页面引用的数据不属于本章：'+sid)
                    result.append(available[key])
    known={d['datasetId'] for d in spec['datasets']}
    return [d for d in merge_data([],result) if d['datasetId'] not in known]
