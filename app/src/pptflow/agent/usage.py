"""Durable admission of actual provider attempts, including nested tool calls."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import time
from uuid import uuid4

current_run = ContextVar('provider_run', default=None)



class RunUsage:
    def __init__(self, store, root, job, request):
        self.store,self.root,self.run_id=store,root,job['id']
        self.text_role='text'
        self.elapsed=job.get('activeSeconds',0)
        self.started=time.monotonic()
        usage_summary(store,job['id'])

    def check(self):
        self.store.check_control(self.root,self.run_id)


@contextmanager
def provider_attempt(model,role):
    scope=current_run.get()
    if scope is None:
        yield {}
        return
    scope.check()
    from .mutation import operation
    binding=operation.get()
    if role=='text':role=getattr(scope,'text_role',role)
    attempt_id=uuid4().hex
    with scope.store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('INSERT INTO provider_attempts VALUES(?,?,?,?,?,?)',
            (attempt_id,scope.run_id,model,role,'unknown',json.dumps(dict(startedAt=time.time(),operation=binding))))
    record=dict(startedAt=time.time(),operation=binding,usage=None,cost=None)
    try:
        yield record
    except BaseException as exc:
        record['httpStatus']=getattr(exc,'code',None) if isinstance(getattr(exc,'code',None),int) else getattr(exc,'http_status',None) or record.get('httpStatus')
        record['outcome']='http_error' if record.get('httpStatus') else 'unknown'
        raise
    else:
        record['outcome']='returned'
    finally:
        record['finishedAt']=time.time()
        with scope.store.connection() as db:
            db.execute('UPDATE provider_attempts SET status=?,record=? WHERE id=?',
                (record.get('outcome','unknown'),json.dumps(record,ensure_ascii=False),attempt_id))


def usage_summary(store,run_id):
    # Old runs already have provider receipts; import them once rather than report zero usage.
    from pathlib import Path
    from hashlib import sha256
    with store.connection() as db:
        count=db.execute('SELECT COUNT(*) FROM provider_attempts WHERE run_id=?',(run_id,)).fetchone()[0]
        row=db.execute('SELECT project FROM runs WHERE id=?',(run_id,)).fetchone()
        if not count and row:
            folder=Path(row['project'])/'ai-runs'/run_id
            for path in folder.rglob('attempt.json'):
                value=json.loads(path.read_text(encoding='utf-8-sig'))
                if value.get('errorCode')=='budget_not_sent':continue
                ident=sha256(str(path).encode()).hexdigest()
                status='returned' if value.get('httpStatus') else 'unknown'
                db.execute('INSERT OR IGNORE INTO provider_attempts VALUES(?,?,?,?,?,?)',
                    (ident,run_id,value.get('model','unknown'),'legacy',status,json.dumps(dict(**value,source='legacy_attempt_file'),ensure_ascii=False)))
    with store.connection() as db:
        rows=db.execute('SELECT id,model,role,status,record FROM provider_attempts WHERE run_id=? ORDER BY rowid',(run_id,)).fetchall()
    records=[{**json.loads(r['record']),'id':r['id'],'model':r['model'],'role':r['role'],'status':r['status']} for r in rows]
    totals={}
    for record in records:
        usage=record.get('usage')
        for key,value in (usage if isinstance(usage,dict) else {}).items():
            if isinstance(value,(int,float)) and not isinstance(value,bool):totals[key]=totals.get(key,0)+value
    return dict(requests=len(records),unknownRequests=sum(r['status']=='unknown' for r in records),
        returnedUsage=totals,attempts=records,cost=None,costNote='未配置可核实的模型定价，金额不作推算。')
