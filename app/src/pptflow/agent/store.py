"""SQLite task snapshots, durable stages and incremental events."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256 as hash_bytes
import json
import os
from pathlib import Path
from .production import studio_enabled
import re
import sqlite3
from uuid import uuid4

from ..runtime import APP, read_json, write_json, write_bytes, sha256
from .mutation import FileLease, ProjectConflict, project_lock, digest, committed_result
from .models import SavedTask, TaskReply, TaskControl, TaskExtend, pending_question


class TaskStopped(Exception):
    """Return to the host at a saved execution boundary."""


def now():
    return datetime.now(timezone.utc).isoformat()


def project_key(root):
    return os.path.normcase(str(Path(root).resolve()))


class TaskStore:
    def __init__(self, directory=None):
        self.directory = Path(directory or APP.parent / ".aippt").resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "agent.sqlite3"
        with self.connection() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise ValueError("运行数据库版本较新，当前程序不能写入")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, project TEXT NOT NULL, request_id TEXT NOT NULL,
                    fingerprint TEXT NOT NULL, status TEXT NOT NULL, snapshot TEXT NOT NULL,
                    created TEXT NOT NULL, UNIQUE(project, request_id));
                CREATE UNIQUE INDEX IF NOT EXISTS one_running_per_project
                    ON runs(project) WHERE status='running';
                CREATE TABLE IF NOT EXISTS steps (
                    run_id TEXT NOT NULL REFERENCES runs(id), name TEXT NOT NULL,
                    result TEXT NOT NULL, files TEXT NOT NULL, PRIMARY KEY(run_id,name));
                CREATE TABLE IF NOT EXISTS events (
                    run_id TEXT NOT NULL REFERENCES runs(id), seq INTEGER NOT NULL,
                    type TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL,
                    PRIMARY KEY(run_id,seq));
                CREATE TABLE IF NOT EXISTS proposals (
                    project TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS settings (
                    name TEXT PRIMARY KEY, value TEXT NOT NULL);
                PRAGMA user_version=1;
                CREATE TABLE IF NOT EXISTS provider_attempts (
                    id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
                    model TEXT NOT NULL, role TEXT NOT NULL, status TEXT NOT NULL, record TEXT NOT NULL);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def get(self, root, run_id):
        if not re.fullmatch(r"[0-9a-f]{32}", run_id or ""):
            raise ValueError("无效任务 ID")
        with self.connection() as db:
            row = db.execute("SELECT snapshot FROM runs WHERE project=? AND id=?", (project_key(root), run_id)).fetchone()
        if not row:
            raise ValueError("当前项目中没有此任务")
        return json.loads(row[0])

    def latest(self, root):
        with self.connection() as db:
            row = db.execute("SELECT snapshot FROM runs WHERE project=? ORDER BY (status='running') DESC, json_extract(snapshot,'$.updatedAt') DESC, rowid DESC LIMIT 1", (project_key(root),)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self,root):
        with self.connection() as db:
            rows=db.execute("SELECT snapshot FROM runs WHERE project=? ORDER BY (status='running') DESC, json_extract(snapshot,'$.updatedAt') DESC, rowid DESC LIMIT 20",(project_key(root),)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def find_request(self, root, request_id):
        with self.connection() as db:
            row = db.execute("SELECT snapshot,fingerprint FROM runs WHERE project=? AND request_id=?", (project_key(root), request_id)).fetchone()
        return (json.loads(row[0]), row[1]) if row else None

    def create(self, root, request_id, fingerprint, action, token, data, metadata, title):
        run_id = uuid4().hex
        folder = Path(root) / "agent-runs" / run_id
        folder.mkdir(parents=True)
        lease = FileLease(folder / "worker.lock")
        try:
            write_bytes(folder / "input.bin", data)
            write_bytes(folder/'project.initial.json',(Path(root)/'project.json').read_bytes())
            write_json(folder / "request.json", {**metadata, "inputSha256": sha256(folder / "input.bin"),
                       "initialProjectSha256":sha256(folder/'project.initial.json')})
            value = dict(id=run_id, action=action, status="running", stage=title, revision=1,
                         expectedToken=token, requestSha256=sha256(folder/'request.json'),
                         createdAt=now(), updatedAt=now(), lastSeq=1)
            if action in ('outline-create','outline-chat','template-analyze'):
                if action=='template-analyze':count=len(metadata.get('templateEntries',[]))
                else:
                    from math import ceil
                    original=read_json(Path(root)/'project.json')
                    count=sum(ceil(sum(len(b.get('text','')) for b in document['blocks'])/12000) for document in original['documents'])+8
                value.update(requestLimit=max(16,count),activeLimit=max(1800,count*180))
            if metadata.get('taskGoal'):
                value['goal'] = metadata['taskGoal']
            if action=='agent':
                parameters=json.loads(data)
                if parameters.get('automatic') and 'maxModelRequests' not in parameters and (metadata.get('outlineSnapshot') or studio_enabled(metadata)):
                    count=len(parameters['reviewSlides']) if parameters.get('reviewSlides') else len(metadata['outlineSnapshot']['outline']['pages']) if metadata.get('outlineSnapshot') else len(read_json(Path(root)/'project.json')['deck']['slides']);studio=studio_enabled(metadata)
                    value['requestLimit']=max(16,count*(7 if studio else 3)+(12 if studio else 8))
                    if studio and 'maxActiveSeconds' not in parameters:value['activeLimit']=max(1800,count*180+600)
            if metadata.get('followupContext'):
                value.update(parentRunId=metadata['parentRunId'],rootRunId=metadata['followupContext']['rootRunId'],
                    roundNumber=len(metadata['followupContext']['rounds'])+1)
            value=SavedTask.model_validate(value).model_dump(mode='json',exclude_none=True)
            with self.connection() as db:
                db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)", (run_id, project_key(root), request_id,
                           fingerprint, "running", json.dumps(value, ensure_ascii=False), value["createdAt"]))
                db.execute("INSERT INTO events VALUES(?,?,?,?,?)", (run_id, 1, "run.created", json.dumps(value, ensure_ascii=False), now()))
            return value, lease
        except sqlite3.IntegrityError as exc:
            lease.close()
            raise ProjectConflict("当前项目已有运行任务，或请求已提交") from exc
        except BaseException:
            lease.close()
            raise

    def update(self, root, run_id, event="run.updated", **fields):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            value = self._update(db, root, run_id, event, **fields)
        return value

    def _update(self, db, root, run_id, event, **fields):
        row = db.execute("SELECT snapshot FROM runs WHERE project=? AND id=?", (project_key(root), run_id)).fetchone()
        if not row:
            raise ValueError("当前项目中没有此任务")
        value = json.loads(row[0])
        value.update(fields, revision=value['revision']+1, lastSeq=value['lastSeq']+1, updatedAt=now())
        value = SavedTask.model_validate(value).model_dump(mode='json', exclude_none=True)
        db.execute('UPDATE runs SET status=?,snapshot=? WHERE id=?', (value['status'], json.dumps(value,ensure_ascii=False), run_id))
        db.execute('INSERT INTO events VALUES(?,?,?,?,?)', (run_id,value['lastSeq'],event,json.dumps(fields,ensure_ascii=False),now()))
        return value

    def control(self, root, run_id, request):
        request = TaskControl.model_validate(request)
        self.get(root, run_id)
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            run = json.loads(db.execute('SELECT snapshot FROM runs WHERE project=? AND id=?',
                (project_key(root),run_id)).fetchone()[0])
            if request.revision > run['revision']:
                raise ProjectConflict('任务修订号无效，请刷新后重试')
            action, status = request.action, run['status']
            target = 'paused' if action=='pause' else 'cancelled'
            if status == target:
                return run
            if status in ('completed','cancelled'):
                raise ProjectConflict('任务已经结束，不能执行此操作')
            if status == 'running':
                if run.get('controlRequested') == action:
                    return run
                if run.get('controlRequested') == 'cancel':
                    raise ProjectConflict('取消请求已保存，不能改为暂停')
                return self._update(db,root,run_id,'run.'+action+'_requested',controlRequested=action,
                    message='已请求'+('暂停' if action=='pause' else '取消')+'，当前操作完成后停止后续执行')
            if action == 'pause' and status not in ('waiting_input','waiting_credentials','waiting_environment','interrupted'):
                if not pending_question(run):
                    raise ProjectConflict('此任务当前不能暂停')
            return self._update(db,root,run_id,'run.'+target,status=target,controlRequested=None,
                pausedFrom=('waiting_input' if pending_question(run) else status) if action=='pause' else None,
                message='已暂停，可以继续已保存任务' if action=='pause' else '已取消，已完成文稿与产物保留')

    def check_control(self, root, run_id):
        run = self.get(root,run_id)
        if run.get('controlRequested') or run['status'] in ('paused','cancelled'):
            raise TaskStopped()

    def start_step(self, root, run_id, name, title):
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            run = json.loads(db.execute('SELECT snapshot FROM runs WHERE project=? AND id=?',
                (project_key(root),run_id)).fetchone()[0])
            if run.get('controlRequested') or run['status'] in ('paused','cancelled'):
                raise TaskStopped()
            if run['status'] != 'running':
                raise ProjectConflict('任务当前不在执行状态')
            return self._update(db,root,run_id,'step.started',stage=title,activeStep=name)

    def settle(self, root, run_id, event, status, *, lease=None, **fields):
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if lease is not None:lease.close()
            run = json.loads(db.execute('SELECT snapshot FROM runs WHERE project=? AND id=?',
                (project_key(root),run_id)).fetchone()[0])
            if run['status'] in ('paused','cancelled','completed'):
                return run
            control = run.get('controlRequested')
            if control and not (control=='pause' and status=='needs_reconcile'):
                stopped = 'paused' if control=='pause' else 'cancelled'
                message = '已暂停，可以继续已保存任务' if control=='pause' else '已取消，已完成文稿与产物保留'
                if status in ('failed','waiting_credentials','waiting_environment','needs_reconcile') and fields.get('message'):
                    message += '；当前操作返回：'+fields['message']
                fields.update(message=message,pausedFrom=('waiting_input' if status=='waiting_input' else 'running') if control=='pause' else None)
                status, event = stopped, 'run.'+stopped
            return self._update(db,root,run_id,event,status=status,controlRequested=None,**fields)

    def reply(self, root, run_id, reply, request_id):
        reply = TaskReply.model_validate(reply)
        if not isinstance(request_id,str) or not 1 <= len(request_id) <= 100:
            raise ValueError('请求 ID 需为 1–100 字')
        payload = reply.model_dump(mode='json')
        with project_lock(root):
            run = self.get(root, run_id)
            _, data = self.request(root, run_id)
            with self.connection() as db:
                records = db.execute("SELECT name,result FROM steps WHERE run_id=? AND name LIKE '%:answer'", (run_id,)).fetchall()
            for record in records:
                saved = json.loads(record['result'])
                if saved['requestId'] == request_id:
                    if saved['input'] != payload:
                        raise ProjectConflict('同一请求 ID 的补充信息已改变')
                    return run, None
            question = pending_question(run)
            if not question or question['step'] != reply.questionStep or run['revision'] != reply.revision:
                raise ProjectConflict('问题或任务状态已更新，请刷新后重试')
            from .goal import GoalRequest
            if int(reply.questionStep.split('-')[1]) >= (run.get('turnLimit') or GoalRequest.model_validate_json(data).maxTurns):
                raise ProjectConflict('本次行动次数已用完，请先继续推进原任务')
            if sha256(Path(root)/'project.json') != run['expectedToken']:
                self.update(root,run_id,status='needs_reconcile',message='等待补充期间文稿已更新；请基于当前文稿发起新任务，现稿已保留。')
                raise ProjectConflict('当前文稿已更新，补充信息未应用到旧任务')
            lease = FileLease(self.folder(root,run_id)/'worker.lock')
            try:
                with self.connection() as db:
                    db.execute('BEGIN IMMEDIATE')
                    receipt = dict(requestId=request_id,input=payload,question=question['question'],projectToken=run['expectedToken'],createdAt=now())
                    db.execute('INSERT INTO steps VALUES(?,?,?,?)', (run_id,reply.questionStep+':answer',json.dumps(receipt,ensure_ascii=False),'{}'))
                    value = self._update(db,root,run_id,'run.answered',status='running',stage='已收到补充信息，正在继续',
                                         message='补充信息已保存，继续原任务',error=None)
                return value, lease
            except sqlite3.IntegrityError as exc:
                lease.close()
                raise ProjectConflict('当前项目已有任务执行，或本问题已经回答') from exc
            except BaseException:
                lease.close()
                raise

    def events(self, root, run_id, after=0):
        self.get(root, run_id)
        if after < 0:
            raise ValueError("事件游标不能为负数")
        with self.connection() as db:
            rows = db.execute("SELECT * FROM events WHERE run_id=? AND seq>? ORDER BY seq LIMIT 100", (run_id, after)).fetchall()
        return [dict(seq=row["seq"], type=row["type"], payload=json.loads(row["payload"]), createdAt=row["created"]) for row in rows]

    def folder(self, root, run_id):
        self.get(root, run_id)
        return Path(root).resolve() / "agent-runs" / run_id

    def request(self, root, run_id):
        folder = self.folder(root, run_id)
        if sha256(folder/'request.json') != self.get(root,run_id)['requestSha256']:
            raise ProjectConflict("任务配置已变更，请建立新任务")
        request = read_json(folder / "request.json")
        if sha256(folder/'project.initial.json')!=request['initialProjectSha256']:
            raise ProjectConflict("任务基准已变更，请建立新任务")
        if sha256(folder / "input.bin") != request["inputSha256"]:
            raise ProjectConflict("任务输入已变更，请建立新任务")
        return request, (folder / "input.bin").read_bytes()

    def step(self, root, run_id, name):
        self.get(root, run_id)
        with self.connection() as db:
            row = db.execute("SELECT result,files FROM steps WHERE run_id=? AND name=?", (run_id, name)).fetchone()
        if not row:
            return None
        for relative, expected in json.loads(row["files"]).items():
            path = (Path(root) / relative).resolve()
            if not path.is_relative_to(Path(root).resolve()) or digest(path) != expected:
                raise ProjectConflict("任务产物已变更，请保留当前文件并建立新任务：" + relative)
        return json.loads(row["result"])

    def finish_step(self, root, run_id, name, result, files):
        root = Path(root).resolve()
        hashes = {Path(path).resolve().relative_to(root).as_posix(): sha256(path) for path in files}
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO steps VALUES(?,?,?,?)", (run_id, name, json.dumps(result, ensure_ascii=False), json.dumps(hashes)))
        return self.update(root, run_id, "step.completed", expectedToken=sha256(root / "project.json"), completedStep=name)

    def proposal(self, root, value=...):
        key = project_key(root)
        with self.connection() as db:
            if value is ...:
                row = db.execute("SELECT value FROM proposals WHERE project=?", (key,)).fetchone()
                return json.loads(row[0]) if row else None
            if value is None:
                db.execute("DELETE FROM proposals WHERE project=?", (key,))
            else:
                db.execute("INSERT OR REPLACE INTO proposals VALUES(?,?)", (key, json.dumps(value, ensure_ascii=False)))

    def setting(self,name,value=...):
        with self.connection() as db:
            if value is ...:
                row=db.execute('SELECT value FROM settings WHERE name=?',(name,)).fetchone()
                return json.loads(row[0]) if row else None
            db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(name,json.dumps(value,ensure_ascii=False)))

    def recover(self, root):
        with self.connection() as db:
            rows = db.execute("SELECT id FROM runs WHERE project=? AND status='running'", (project_key(root),)).fetchall()
        for row in rows:
            try:
                lease = FileLease(self.folder(root, row["id"]) / "worker.lock")
            except ProjectConflict:
                continue
            with lease:
                if self.get(root,row['id'])['status']!='running':
                    continue
                try:
                    with project_lock(root):
                        self.settle(root, row["id"], "run.interrupted", status="interrupted",
                                    message="服务已重启，已保存进度。可继续任务；结果不明的模型请求不会自动重发。")
                except ProjectConflict as exc:
                    self.update(root, row["id"], status="needs_reconcile", message=str(exc),controlRequested=None,pausedFrom=None)

    def resume(self, root, run_id, extension=None):
        extension = TaskExtend.model_validate(extension) if extension is not None else None
        with project_lock(root):
            job = self.get(root, run_id)
            if extension:
                if job['revision'] != extension.revision:
                    raise ProjectConflict('任务状态已更新，请刷新后重试')
                if job['action'] != 'agent' or job['status'] != 'attention' or (job.get('result') or {}).get('status') not in ('budget_reached','request_limit'):
                    raise ProjectConflict('只有达到行动上限的智能体任务可增加额度')
            elif job["status"] not in ("interrupted", "failed", "paused", "waiting_credentials", "waiting_environment"):
                raise ProjectConflict("此任务当前不能继续")
            token = job["expectedToken"]
            # A project may have committed just before its stage receipt was saved.
            intents=[read_json(p) for p in (Path(root)/'.pptflow/commits').glob('*/intent.json')]
            while True:
                next_token=next((i['afterToken'] for i in intents if i['status']=='committed'
                    and (i.get('operation') or '').startswith(run_id+':') and i['beforeToken']==token
                    and i['afterToken']!=token),None)
                if next_token is None:
                    break
                token=next_token
            if sha256(Path(root) / "project.json") != token:
                self.update(root, run_id, status="needs_reconcile", message="项目已更新，旧任务未覆盖当前文稿；请基于当前版本建立新任务。")
                raise ProjectConflict("项目已更新，不能直接应用旧任务")
            metadata, data = self.request(root, run_id)
            fields = {}
            if job['action']!='agent' and (job.get('result') or {}).get('status')=='request_limit':
                fields.update(requestLimit=(job.get('requestLimit') or 16)*2,activeLimit=(job.get('activeLimit') or 1800)*2)
            if job['action']=='agent':
                parameters=json.loads(data)
                if parameters.get('automatic') and 'maxModelRequests' not in parameters and (metadata.get('outlineSnapshot') or studio_enabled(metadata)):
                    count=len(parameters['reviewSlides']) if parameters.get('reviewSlides') else len(metadata['outlineSnapshot']['outline']['pages']) if metadata.get('outlineSnapshot') else len(read_json(Path(root)/'project.json')['deck']['slides']);studio=studio_enabled(metadata)
                    fields['requestLimit']=max(job.get('requestLimit',16),count*(7 if studio else 3)+(12 if studio else 8))
                    if studio and 'maxActiveSeconds' not in parameters:fields['activeLimit']=max(job.get('activeLimit') or 1800,count*180+600)
            if extension:
                from .goal import GoalRequest
                fields['turnLimit'] = (job.get('turnLimit') or GoalRequest.model_validate_json(data).maxTurns) + extension.additionalTurns
                original=GoalRequest.model_validate_json(data)
                fields['requestLimit']=(job.get('requestLimit') or original.maxModelRequests)+extension.additionalRequests
                fields['activeLimit']=(job.get('activeLimit') or original.maxActiveSeconds)+extension.additionalActiveSeconds
            if job['status']=='paused' and job.get('pausedFrom')=='waiting_input':
                return self.update(root,run_id,'run.resumed',status='waiting_input',pausedFrom=None,
                    message=(job.get('result') or {}).get('question','等待补充信息'),expectedToken=token), None
            lease = FileLease(self.folder(root, run_id) / "worker.lock")
            try:
                value = self.update(root, run_id, 'run.extended' if extension else 'run.resumed', status="running",
                    message='行动额度已增加，正在继续原任务' if extension else '正在继续已保存任务',
                    error=None, expectedToken=token,pausedFrom=None,controlRequested=None,**fields)
                return value, lease
            except sqlite3.IntegrityError as exc:
                lease.close()
                raise ProjectConflict("当前项目已有任务运行") from exc
            except BaseException:
                lease.close()
                raise
