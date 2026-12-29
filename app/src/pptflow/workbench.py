"""Loopback browser entry point for one existing or newly initialized project."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Lock, Thread
from urllib.parse import unquote, urlsplit, parse_qs
from uuid import uuid4

from .production_scope import production_scope
from .compiler import build_project, find_build, render_project
from .contracts import Project, contained, load_project
from .ingest import ingest_project
from .layouts import LayoutCatalog
from .planning import plan_project
from .preview import preview_project
from .providers import ProviderConfig
from .providers.text import ProviderFailure, probe
from .revision import revise_project
from .runtime import APP, init_project, read_json, sha256, write_json
from .workbench_ai import starter_catalog
from .agent.workbench import PersistentTasks
from .agent.mutation import ProjectConflict, FileLease
from .agent.store import TaskStore
from .agent.inspection import registered_workflows, task_trace
from .agent.capabilities import capability_state
from .settings import Appearance, ImageModelSession

WEB = APP / "web"
DEFAULT_LAYOUTS = APP / "layouts/research-editorial.json"
MAX_UPLOAD = 60 * 1024 * 1024
MATERIALS = {".pdf", ".csv", ".xlsx", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".md", ".docx", ".pptx"}


def start_project(root):
    init_project(root)
    spec = read_json(APP / "examples/minimal-project/project.json")
    theme = read_json(APP / "themes/research-editorial.json")
    spec.update(theme=theme, sources=[], documents=[], datasets=[], ledger={"claims": []},
                assetManifest={"schemaVersion": 1, "assets": []})
    spec["brief"].update(scene="research", purpose="新建演示文稿", audience="待填写")
    spec["deck"].update(deckId="presentation", themeRef=f"{theme['themeId']}@{theme['revision']}", revision=1, slides=[
        dict(slideId="cover", role="cover", headline="新建演示文稿", background="dark", elements=[
            dict(id="headline", type="text", style="title", textFrom="headline", boxPt=dict(x=55, y=152, w=850, h=90)),
            dict(id="hint", type="text", style="muted", text="填写主题后，从工作台生成初稿。",
                 boxPt=dict(x=55, y=245, w=850, h=50))
        ])
    ])
    write_json(root / "project.json", Project.model_validate(spec).model_dump(mode="json"))
    write_json(root / "layouts.json", starter_catalog())


def last_delivery(root,token,store=None):
    """Read the last successful Office export without promoting a candidate build."""
    file=Path(root)/'last-successful-delivery.json'
    if not file.is_file():return dict(status='unverified')
    try:
        from .audit import inspect_office
        value=read_json(file);build=find_build(root,value['buildId']);report=contained(build,value['officeReport'])
        if sha256(build/'deck.pptx')!=value['buildSha256'] or sha256(build/'project.json')!=value['projectToken'] or sha256(report)!=value['officeReportSha256']:
            return dict(status='unverified')
        inspect_office(build,report)
        run_id=value.get('runId','')
        if not re.fullmatch(r'[0-9a-f]{32}',run_id):return dict(status='unverified')
        folder=Path(root)/'ai-runs'/run_id/'codex';published=read_json(folder/'published.json')
        if published.get('buildId')!=value['buildId'] or (published.get('pageInputs') or {}).get('hash')!=value.get('pageInputsHash'):return dict(status='unverified')
        metadata=read_json(Path(root)/'agent-runs'/run_id/'request.json')
        if (metadata.get('resourcePlan') or {}).get('pending'):
            if store is None:return dict(status='unverified')
            metadata,_=store.request(root,run_id)
        from .agent.codex_tools import publication_current
        current=publication_current(Path(root),folder,metadata)
        if current.get('current') is None:return dict(status='unverified')
        return dict(status='current' if current['current'] and value['projectToken']==token else 'stale',buildId=value['buildId'],render=report.parent.name,qualityStatus=value.get('qualityStatus'))
    except (ValueError,OSError,KeyError,TypeError,IndexError):return dict(status='unverified')


class Workbench(PersistentTasks):
    def __init__(self, root, config, layouts, model=None, image_model=None):
        self.root = root
        self.config = config
        self.layouts = layouts
        self.model = model
        self.image_model=image_model
        self.init_tasks(config.get("agentStateDir"))

    @property
    def spec_path(self):
        return self.root / "project.json"

    def catalog(self, spec):
        revision = spec.deck.revision
        candidates = [self.layouts] if self.layouts else [
            self.root / "revisions" / f"{revision:04d}" / "layouts.json",
            self.root / "layouts.json", DEFAULT_LAYOUTS
        ]
        for file in candidates:
            if not file.is_file():
                continue
            catalog = LayoutCatalog.model_validate(read_json(file))
            if catalog.themeRef == spec.deck.themeRef and catalog.canvas == spec.deck.canvas:
                return file, f"{catalog.catalogId}@{catalog.revision}"
        return None, None

    def state(self):
        job = self.job
        content = self.spec_path.read_bytes()
        spec = Project.model_validate_json(content.decode("utf-8-sig"))
        data = spec.model_dump(mode="json")
        manifest = read_json(self.root / "manifest.json")
        _, catalog_ref = self.catalog(spec)
        sources = []
        for source in spec.sources:
            document = next((d for d in spec.documents if d.sourceId == source.sourceId), None)
            blocks = document.blocks if document else []
            display_name=data['officeSource']['filename'] if data.get('officeSource') and source.path==data['officeSource']['path'] else Path(source.path).name
            sources.append(dict(id=source.sourceId, name=display_name, origin=source.origin,
                                count=len(blocks), blocks=[
                                    dict(id=b.blockId, kind=b.kind, text=b.text[:1100],
                                         locator=b.locator.model_dump(exclude_none=True), issues=b.issues)
                                    for b in blocks[:10]
                                ]))
        build = None
        for build_id in reversed(manifest["builds"]):
            folder = find_build(self.root, build_id)
            receipt = read_json(folder / "build.json")
            if receipt["status"] not in ("built", "rendered", "audited"):
                continue
            current = read_json(folder / "project.json") == data
            render = self.office(folder, receipt)
            preview_file = folder / "preview/preview.json"
            preview = preview_file.is_file() and (folder / "preview/index.html").is_file() and all(
                read_json(preview_file)["sourceHashes"].get(name) == sha256(APP / "node/preview" / name)
                for name in ("viewer.js", "viewer.css")
            )
            build = dict(id=build_id, revision=receipt["revision"], current=current,
                         preview=preview, office=render is not None,
                         reviewed=receipt["status"] == "audited", pptxSha256=receipt["outputSha256"])
            break
        from hashlib import sha256 as digest
        token = digest(content).hexdigest()
        proposal = self.proposal
        if proposal and proposal["token"] != token:
            proposal = None
        from .editor import history_state
        from .agent.progress import execution_state
        from .agent.routes import default_workflow,ROUTES
        return dict(project=self.root.name, brief=data["brief"], deck=data["deck"], theme=data['theme'], token=token,workflowRef=default_workflow(self.config),creationRoutes=ROUTES,editorHistory=history_state(self.root),
                    execution=execution_state(self.store,self.root,job['id']) if job else None,
                    officeSource=data.get('officeSource'),sources=sources, datasets=data['datasets'], assets=[a for a in data["assetManifest"]["assets"] if a["kind"] == "image"],
                    catalog=catalog_ref, build=build, delivery=last_delivery(self.root,token,self.store), job=job, proposal=proposal,
                    model=self.model.status() if self.model else None,
                    imageModel=self.image_model.status() if self.image_model else None,
                    modelCapabilities=capability_state(self.store,self.model.connection[0].model_dump(mode='json')) if self.model else {},
                    appearance=self.store.setting('appearance') or Appearance().model_dump(mode='json'))

    @staticmethod
    def office(folder, receipt):
        if not receipt["files"].get("render"):
            return None
        report = contained(folder, receipt["files"]["render"])
        data = read_json(report)
        return (report.parent, data) if data["status"] == "completed" else None

    def generated_image(self,run_id,step):
        if not re.fullmatch(r'turn-[0-9]{2,}',step):raise ValueError('无效图片步骤')
        self.store.request(self.root,run_id)
        saved=self.store.step(self.root,run_id,step+':image-candidate')
        if not saved:raise ValueError('本次尚无已保存的生成图片')
        asset=saved['asset']
        return contained(self.root,asset['path']),asset['sha256']

    def artifact(self, build_id, name, render_id=None):
        folder = find_build(self.root, build_id)
        receipt = read_json(folder / "build.json")
        if not receipt["outputSha256"]:
            raise ValueError("构建尚未完成")
        if name == "deck.pptx":
            return contained(folder, name), receipt["outputSha256"]
        if name == "preview":
            meta = read_json(contained(folder, "preview/preview.json"))
            if meta["pptxSha256"] != receipt["outputSha256"]:
                raise ValueError("浏览器预览和构建不一致")
            return contained(folder, "preview/index.html"), meta["htmlSha256"]
        if name == "deck.pdf" or re.fullmatch(r"slide-[0-9]{3,5}\.png", name):
            if render_id is not None:
                if not re.fullmatch(r'[A-Za-z0-9-]+',render_id):raise ValueError('无效导出版本')
                report=contained(folder,'render/'+render_id+'/office-result.json')
                data=read_json(report)
                if data.get('status')!='completed' or data.get('cleanupError') or data.get('sourceSha256')!=receipt['outputSha256'] or not data.get('sourceUnchanged'):
                    raise ValueError('导出版本与 PPTX 不一致')
                office=(report.parent,data)
            else: office = self.office(folder, receipt)
            if office:
                render, report = office
                record = next((a for a in report["artifacts"] if a["file"] == name), None)
                if record:
                    return contained(render, name), record["sha256"]
        raise ValueError("构建中无此产物")



class Conflict(ValueError):
    pass


class ModelSession:
    def __init__(self, path, on_change=None):
        self.connection = (ProviderConfig.model_validate(path if isinstance(path,dict) else read_json(path)), None)
        self.on_change=on_change
        self.lock = Lock()
        self.check = dict(status="untested", message="连接尚未测试")

    def status(self):
        with self.lock:
            config, key = self.connection
            check = dict(self.check)
        return dict(ready=self._ready(config, key), model=config.model, protocol=config.protocol,
                    transport=dict(streaming=config.streaming,idleTimeoutSeconds=config.streamIdleTimeoutSeconds),
                    endpoint=config.endpoint, host=urlsplit(config.endpoint).netloc,check=check)

    def _matches_current(self, config, key):
        """Called with the lock held; ignore results for a replaced credential."""
        current, session_key = self.connection
        return key is not None and config == current.model_dump(mode="json") and key == self._effective_key(current, session_key)

    @staticmethod
    def _failed_check(failure, key):
        result = dict(status="failed", message=str(failure), **failure.details())
        for field in ("message", "hint"):
            if isinstance(result.get(field), str):
                result[field] = result[field].replace(key, "[REDACTED]")
        return result

    def failed(self, config, key, failure):
        with self.lock:
            if self._matches_current(config, key):
                self.check = self._failed_check(failure, key)

    def succeeded(self, config, key):
        with self.lock:
            if self._matches_current(config, key):
                self.check = dict(status="passed", message="模型请求已成功完成")

    def test(self):
        with self.lock:
            if self.check["status"] == "testing":
                raise Conflict("正在测试连接，请稍候")
            original = self.connection
            provider, key = self._credentials_locked()
            self.check = dict(status="testing", message="正在测试模型 JSON 响应")
        try:
            latency = probe(provider, key)
            result = dict(status="passed", message="模型 JSON 响应测试通过", latencyMs=latency)
        except ProviderFailure as exc:
            result = self._failed_check(exc, key)
        except Exception:
            result = dict(status="failed", message="连接测试未能完成", code="test",
                          hint="检查服务日志并重新测试。")
        with self.lock:
            if original != self.connection:
                raise Conflict("连接配置已变更，请重新测试")
            if key != self._effective_key(*original):
                self.check = dict(status="untested", message="连接尚未测试")
                raise Conflict("连接配置已变更，请重新测试")
            self.check = result
        return self.status()

    @staticmethod
    def _valid_format(key):
        return all(33 <= ord(ch) <= 126 for ch in key)

    @classmethod
    def _effective_key(cls, config, session_key):
        """Use only the explicit session credential or this provider's registered environment."""
        if config.model == "REPLACE_WITH_AVAILABLE_MODEL":
            return None
        key = (session_key or "").strip()
        if not key and config.apiKeyEnv:
            key = (os.environ.get(config.apiKeyEnv) or "").strip()
        return key if key and cls._valid_format(key) else None

    @classmethod
    def _ready(cls, config, key):
        return cls._effective_key(config, key) is not None

    def _credentials_locked(self):
        config, session_key = self.connection
        key = self._effective_key(config, session_key)
        if key is None:
            raise ValueError("请先在网页的模型连接中填写模型和密钥")
        return config, key

    def credentials(self):
        with self.lock:
            config, key = self._credentials_locked()
            return config.model_dump(mode="json"), key

    def connect(self, data):
        fields = json.loads(data)
        if not isinstance(fields, dict) or any(not isinstance(fields[name], str)
                for name in ("key", "protocol", "endpoint", "model") if name in fields):
            raise ValueError("连接配置需包含文本格式的接口地址、协议、模型名和密钥")
        key = fields.get("key", "").strip()
        if len(key) > 1024 or not self._valid_format(key):
            raise ValueError("密钥格式无效")
        with self.lock:
            original = self.connection
        current, previous_key = original
        updates = {name: fields[name].strip() for name in ("protocol", "endpoint", "model") if name in fields}
        if "endpoint" in updates:
            endpoint = updates["endpoint"].rstrip("/")
            if urlsplit(endpoint).path in ("", "/v1"):
                endpoint += ("/v1" if not urlsplit(endpoint).path else "") + (
                    "/responses" if updates.get("protocol", current.protocol) == "responses" else "/chat/completions")
            updates["endpoint"] = endpoint
            if endpoint != current.endpoint:
                # A process environment credential is bound to the previously configured destination.
                updates["apiKeyEnv"] = ""
        changed = any(value != getattr(current, name) for name, value in updates.items())
        if changed and not key:
            raise ValueError("切换连接配置时请填写该服务的密钥")
        config = ProviderConfig.model_validate({**current.model_dump(), **updates})
        with self.lock:
            if original != self.connection:
                raise Conflict("连接配置已变更，请重新保存")
            if config != current or (key and key != previous_key):
                self.check = dict(status="untested", message="连接尚未测试")
            if self.on_change:
                self.on_change(config.model_dump(mode='json'))
            self.connection = (config, key or previous_key)
        return self.status()


def serve(project, config, port, example=False, layouts=None, *, new=False, provider=None, projects_dir=None):
    from .runtime_identity import RuntimeIdentity
    identity = RuntimeIdentity(project, port)
    if config.get('skillRegistry'):
        from .agent.skills import register_skill_pack
        selected=register_skill_pack(config['skillRegistry'])
        if selected:config={**config,'defaultWorkflow':selected}
    root = Path(project).resolve()
    if new:
        start_project(root)
    elif example:
        init_project(root, example=True)
    spec = load_project(root)
    catalog = Path(layouts).resolve() if layouts else None
    default_provider = APP / "config/provider.local.json"
    settings=TaskStore(config.get('agentStateDir'))
    model = ModelSession(Path(provider) if provider else (settings.setting('mainModel') or (default_provider if default_provider.is_file()
                         else APP / "config/provider.example.json")),on_change=lambda value:settings.setting('mainModel',value))
    image_model=ImageModelSession(settings)
    projects = Path(projects_dir).resolve() if projects_dir else APP.parent / "aippt-projects"
    bench = Workbench(root, config, catalog, model, image_model)
    benches = {"": bench}
    projects_lock = Lock()
    if catalog and not bench.catalog(spec)[0]:
        raise ValueError("--layouts 必须与项目的主题和画布匹配")

    def route(path):
        match = re.match(r"^/p/([0-9a-f]{32})(/.*)$", path)
        if not match:
            return "", path, bench
        project_id, path = match.groups()
        if project_id not in benches:
            folder = projects / project_id
            if not folder.resolve().is_relative_to(projects) or not (folder / "project.json").is_file():
                raise ValueError("项目不存在")
            with projects_lock:
                if project_id not in benches:
                    benches[project_id] = Workbench(folder, config, None, model, image_model)
        return project_id, path, benches[project_id]

    def project_list():
        entries = [{"name": read_json(root / "project.json")["brief"]["purpose"], "url": "/"}]
        if projects.is_dir():
            for folder in sorted(projects.iterdir()):
                if not re.fullmatch(r"[0-9a-f]{32}", folder.name) or not folder.resolve().is_relative_to(projects):
                    continue
                file = folder / "project.json"
                if file.is_file():
                    entries.append({"name": read_json(file)["brief"]["purpose"], "url": f"/p/{folder.name}/"})
        return entries

    class Handler(BaseHTTPRequestHandler):
        def headers_for(self, status, kind, size, name=None):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; "
                             "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                             "object-src 'none'; frame-ancestors 'self'; base-uri 'none'")
            if name:
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.end_headers()

        def respond(self, status, value):
            data = json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.headers_for(status, "application/json; charset=utf-8", len(data))
            self.wfile.write(data)

        def check_host(self):
            return self.headers.get("Host") == host

        def do_GET(self):
            return self.in_project(self.project_get)

        def do_POST(self):
            return self.in_project(self.project_post)

        def in_project(self,handle):
            if not self.check_host():return self.respond(403,{'error':'请使用工作台本机地址'})
            try:resolved=route(urlsplit(self.path).path)
            except ValueError as exc:return self.respond(404,{'error':str(exc)})
            with production_scope(resolved[2].root):return handle(resolved)

        def project_get(self,resolved):
            if not self.check_host():
                return self.respond(403, {"error": "请通过工作台启动时显示的本机地址访问"})
            match = None
            task_match = None
            try:
                _, path, active = resolved
                match = re.fullmatch(r"/artifacts/([A-Za-z0-9-]+)/([A-Za-z0-9.-]+)", path)
                image_match=re.fullmatch(r'/api/agent/runs/([0-9a-f]{32})/images/(turn-[0-9]{2,})',path)
                original=re.fullmatch(r'/api/agent/runs/([0-9a-f]{32})/originals/([1-9][0-9]{0,4})\.jpg',path)
                if original:
                    from .agent.library_tools import bound_preview
                    metadata,_=active.store.request(active.root,original[1])
                    try:
                        data=bound_preview(metadata,int(original[2]))
                    except ValueError as exc:
                        return self.respond(404,dict(error=str(exc)))
                    self.headers_for(200,'image/jpeg',len(data))
                    self.wfile.write(data)
                    return
                if path == "/api/state":
                    return self.respond(200, active.state())
                photo=re.fullmatch(r'/api/outline/photos/([A-Za-z][A-Za-z0-9_.-]*)',path)
                if photo:
                    from .photo_crop import preview
                    try:data=preview(active.root,load_project(active.root).model_dump(mode='json'),photo[1])
                    except (ValueError,OSError):return self.respond(404,dict(error='来源照片不可用'))
                    self.headers_for(200,'image/png',len(data))
                    self.wfile.write(data)
                    return
                if path == '/api/runtime':
                    return self.respond(200, identity.report(active.root))
                if path=='/api/outline':
                    from .planning.draft import outline_state
                    return self.respond(200,dict(draft=outline_state(active.root)))
                if path == "/api/projects":
                    return self.respond(200, project_list())
                if path=='/api/settings':
                    return self.respond(200,dict(appearance=settings.setting('appearance') or Appearance().model_dump(mode='json'),mainModel=model.status(),imageModel=image_model.status()))
                if path == '/api/agent/runs':
                    return self.respond(200,active.store.list(active.root))
                if path == '/api/agent/workflows':
                    return self.respond(200,dict(workflows=registered_workflows()))
                if path=='/api/design-library':
                    from .design_library import summary
                    from .agent.codex_context import composition_styles,palette_profiles
                    from .agent.upstream_studio import resource_catalog
                    return self.respond(200,dict(styles=summary(),upstream=resource_catalog(),compositionStyles=composition_styles(),paletteProfiles=palette_profiles()))
                if path=='/api/template-library':
                    from .template_library import catalog as template_catalog
                    return self.respond(200,template_catalog())
                if path=='/api/resource-library' or path.startswith('/api/resource-library/'):
                    from . import resource_library as library
                    query = parse_qs(urlsplit(self.path).query)
                    if path=='/api/resource-library':
                        return self.respond(200,library.search(config,query))
                    if path=='/api/resource-library/info':
                        return self.respond(200,library.info(config))
                    if path=='/api/resource-library/detail':
                        return self.respond(200,library.detail(config,query))
                    if path=='/api/resource-library/duplicates.csv':
                        data = library.dedup_report(config)
                        self.headers_for(200,'text/csv; charset=utf-8',len(data),'ppt-content-groups.csv')
                        self.wfile.write(data)
                        return
                    page = re.fullmatch(r'/api/resource-library/page/([a-f0-9]{32})/([1-9][0-9]*)\.jpg',path)
                    if page:
                        data = library.preview(config,page[1],int(page[2]),query.get('size')==['original'])
                        self.headers_for(200,'image/jpeg',len(data))
                    else:
                        return self.respond(404,{'error':'未找到资源。'})
                    self.wfile.write(data)
                    return
                if path == '/api/annotations':
                    from .annotations import read_annotations
                    query = parse_qs(urlsplit(self.path).query)
                    return self.respond(200, read_annotations(query.get('source', [''])[0],
                                                              query.get('since', [''])[0],config=config))
                if path=='/api/quark-gallery':
                    from .quark_gallery import search
                    return self.respond(200,search(config,parse_qs(urlsplit(self.path).query)))
                if path=='/api/template-index':
                    from .template_index import TemplateIndex,directory
                    query=parse_qs(urlsplit(self.path).query)
                    return self.respond(200,TemplateIndex(directory(config)).search(query.get('q',[''])[0],max(0,int(query.get('offset',['0'])[0])),min(60,max(1,int(query.get('limit',['24'])[0]))),query.get('status',['all'])[0]))
                skill_match=re.fullmatch(r'/api/agent/skills/([A-Za-z][A-Za-z0-9_.-]*@[1-9][0-9]*)',path)
                if skill_match:
                    from .agent.inspection import skill_detail
                    return self.respond(200,skill_detail(skill_match[1]))
                step_match=re.fullmatch(r'/api/agent/runs/([0-9a-f]{32})/step',path)
                if step_match:
                    from .agent.inspection import step_detail
                    step_id=parse_qs(urlsplit(self.path).query).get('id',[''])[0]
                    return self.respond(200,step_detail(active.store,active.root,step_match[1],step_id))
                task_match=re.fullmatch(r'/api/agent/runs/([0-9a-f]{32})(/events|/trace|/graph|/summary|/deliverables)?',path)
                if task_match:
                    run_id=task_match[1]
                    if task_match[2] in ('/summary','/deliverables'):
                        from .agent.delivery import run_summary
                        summary=run_summary(active.store,active.root,run_id)
                        return self.respond(200,summary if task_match[2]=='/summary' else dict(deliverables=summary['deliverables'],checks=summary['checks']))
                    if task_match[2] == '/graph':
                        from .agent.trace_flow import execution_graph
                        query=parse_qs(urlsplit(self.path).query);after=int(query.get('after',['0'])[0])
                        return self.respond(200,execution_graph(active.store,active.root,run_id,after,query.get('projectToken',[None])[0]))
                    if task_match[2] == '/trace':
                        return self.respond(200,task_trace(active.store,active.root,run_id))
                    if task_match[2] == '/events':
                        after=int(parse_qs(urlsplit(self.path).query).get('after',['0'])[0])
                        events=active.store.events(active.root,run_id,after)
                        return self.respond(200,dict(events=events))
                    return self.respond(200,active.store.get(active.root,run_id))
                static = {"/workbench.css":"workbench.css", "/": "index.html", "/app.js": "app.js", "/views.js":"views.js", "/outline.js":"outline.js", "/desktop.js":"desktop.js", "/templates.js":"templates.js", "/quark-gallery.js":"quark-gallery.js", "/progress.js":"progress.js", "/records.js":"records.js", "/records.css":"records.css", "/style.css": "style.css"}
                name = None
                static.update({'/resources.js':'resources.js','/resources.css':'resources.css'})
                if path in static:
                    file = WEB / static[path]
                elif re.fullmatch(r'/design-library/(?:(cobalt|clay|forest)\.(png|pptx)|presentation-core\.pptx)',path):
                    file=WEB/path.lstrip('/')
                    if file.suffix=='.pptx':name=file.name
                elif re.fullmatch(r'/template-library/(presentation_core|editorial_bleed)\.(png|pptx)',path):
                    file=WEB/path.lstrip('/')
                    if file.suffix=='.pptx':name=file.name
                elif re.fullmatch(r'/template-library/(presentation_core|editorial_bleed)/[0-9]{2}\.jpg',path):
                    file=WEB/path.lstrip('/')
                elif re.fullmatch(r'/template-library/[a-z][a-z0-9-]{0,63}/(?:[0-9]{2}\.jpg|overview\.png|template\.pptx)',path):
                    from .template_library import public_file
                    file=public_file(path)
                    if file.suffix=='.pptx':name=file.name
                elif re.fullmatch(r'/api/quark-gallery/review/[a-f0-9]{64}\.jpg',path):
                    from .template_review import material_path
                    file=material_path(config,Path(path).stem)
                elif re.fullmatch(r'/api/quark-gallery/overview/[a-f0-9]{64}\.jpg',path):
                    from .template_overview import overview_file
                    file=overview_file(config,Path(path).stem)
                elif re.fullmatch(r'/api/quark-gallery/native/[a-f0-9]{64}\.png',path):
                    from .template_sources import native_preview
                    file=native_preview(config,Path(path).stem)
                elif re.fullmatch(r'/api/template-index/[0-9a-f]{32}/preview',path):
                    from .template_index import TemplateIndex,directory
                    data=TemplateIndex(directory(config)).preview_bytes(path.split('/')[3])
                    self.headers_for(200,'image/jpeg',len(data));self.wfile.write(data);return
                elif image_match:
                    file,expected=active.generated_image(*image_match.groups())
                    if sha256(file)!=expected:raise ValueError('生成图片已改变')
                elif match:
                    file, expected = active.artifact(*match.groups(),render_id=parse_qs(urlsplit(self.path).query).get('render',[None])[0])
                    if sha256(file) != expected:
                        raise ValueError("产物已修改，请重新生成")
                    if file.suffix in {".pptx", ".pdf"}:
                        name = file.name
                else:
                    return self.respond(404, {"error": "页面不存在"})
                kind = mimetypes.guess_type(file)[0] or "application/octet-stream"
                if file.suffix in {".html", ".js", ".css"}:
                    kind += "; charset=utf-8"
                with file.open("rb") as stream:
                    self.headers_for(200, kind, file.stat().st_size, name)
                    shutil.copyfileobj(stream, self.wfile)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except ProjectConflict as exc:
                self.respond(409, {"error": str(exc)})
            except (ValueError, OSError) as exc:
                self.respond(404 if match or task_match else 500, {"error": str(exc)})

        def project_post(self,resolved):
            if (not self.check_host() or self.headers.get("X-Pptflow") != "workbench"
                    or self.headers.get("Origin") not in (None, f"http://{host}")):
                return self.respond(403, {"error": "请从本机工作台提交操作"})
            try:
                _, path, active = resolved
                action = path.removeprefix("/api/")
                control=re.fullmatch(r'/api/agent/runs/([0-9a-f]{32})/control',path)
                followup=re.fullmatch(r'/api/agent/runs/([0-9a-f]{32})/(followups|continue)',path)
                if not path.startswith("/api/") or action not in {
                    "create-document", "independent-review", "resource-library/sync", "resource-library/inspect",
                    "upload", "plan", "patch", "build", "render", "ai-plan", "ai-revise", "ai-apply", "agent", "outline-create", "outline-chat", "outline-save", "editor-undo", "editor-redo", "slide-edit", "office-import", "office-open", "office-sync", "new-project", "model", "model-test", "model-diagnostics", "model-capability", "image-model", "settings/appearance", "template-index/import", "quark-gallery/preview", "quark-gallery/adapt", "quark-gallery/review", "quark-gallery/material", "template-analyze", "template-match"
                } and not control and not followup:
                    return self.respond(404, {"error": "操作不存在"})
                length = int(self.headers.get("Content-Length", "0"))
                if action=='quark-gallery/material':
                    if not 0 < length <= 150*1024*1024:
                        return self.respond(413, {'error':'复核材料超过 150 MB，请先在本机登记原生封面。'})
                elif not 0 < length <= MAX_UPLOAD:
                    return self.respond(413, {"error": "请选择不超过 60 MB 的文件"})
                filename = unquote(self.headers.get("X-Filename", ""))
                source_id = self.headers.get("X-Source-ID", "")
                origin = unquote(self.headers.get("X-Source-Origin", ""))
                if action == "upload" and (Path(filename).suffix.lower() not in MATERIALS
                        or Path(filename).is_reserved()
                        or re.search(r'[\\/:*?"<>|\x00-\x1f]', filename)
                        or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,79}", source_id)
                        or not origin.strip()):
                    raise ValueError("请提供有效来源 ID，并选择 PDF、DOCX、PPTX、TXT/MD、CSV/XLSX 或受支持的图片")
                data = self.rfile.read(length)
                desktop_baseline_build_id=None
                if len(data) != length:
                    raise ValueError("文件上传不完整")
                if action=='resource-library/inspect':
                    from .resource_native import inspect_page
                    payload=json.loads(data)
                    if not isinstance(payload,dict):
                        raise ValueError('请选择一张原页。')
                    result=inspect_page(config,payload.get('code'),payload.get('page'),payload.get('source'))
                    result.pop('localStructure',None)  # detail returns redacted object metadata
                    return self.respond(200,result)
                if action=='resource-library/sync':
                    from .resource_library import sync
                    return self.respond(200,sync(config))
                if action=='independent-review':
                    from .agent.vision import BlindRequest,independent_review
                    return self.respond(200,independent_review(active,model,BlindRequest.model_validate_json(data)))
                if action=='template-match':
                    from .template_match import MatchRequest, match_outline
                    match = MatchRequest.model_validate_json(data)
                    return self.respond(200, match_outline(active.root, match.outline.model_dump(mode='json'),
                                                           match.templateId, match.route,resource_plan={},config=config,
                                                           photo_subjects=match.photoSubjects,design_preference=match.compositionStyle))
                if action=='office-open':
                    from .office_bridge import open_in_desktop
                    request=json.loads(data)
                    return self.respond(200,open_in_desktop(active.root,request['buildId'],request.get('application','default')))
                if action=='office-sync':
                    from .office_bridge import desktop_sync_input
                    request=json.loads(data);build_id=request['buildId']
                    edited=desktop_sync_input(active.root,build_id,self.headers.get('X-Project-Token'))
                    desktop_baseline_build_id=build_id
                    data=edited.read_bytes();action='office-import';filename='桌面修改稿.pptx'
                if action=='office-import' and (Path(filename).suffix.lower()!='.pptx' or Path(filename).name!=filename or re.search(r'[\\/:*?"<>|\x00-\x1f]',filename)):
                    raise ValueError('请选择修改后的 .pptx 文件')
                if followup:
                    if followup[2]=='continue':
                        return self.respond(202,active.rebase_task(followup[1],json.loads(data),self.headers.get('X-Request-ID') or uuid4().hex))
                    from .agent.models import TaskFollowup
                    return self.respond(202,active.followup_task(followup[1],TaskFollowup.model_validate_json(data),
                        self.headers.get('X-Request-ID') or uuid4().hex))
                if control:
                    request=json.loads(data)
                    if request.get('action')=='extend':
                        raise ValueError('扩额操作已不支持；任务不再设置人工额度')
                    if request.get('action') in ('pause','cancel'):
                        from .agent.models import TaskControl
                        return self.respond(202,active.control_task(control[1],TaskControl.model_validate(request)))
                    if request.get('action')=='reply':
                        from .agent.models import TaskReply
                        return self.respond(202,active.reply_task(control[1],TaskReply.model_validate(request),
                            self.headers.get('X-Request-ID') or uuid4().hex))
                    if request.get('action')!='resume':
                        raise ValueError('当前支持继续任务或补充问题信息')
                    current=active.store.get(active.root,control[1])
                    if request.get('revision')!=current['revision']:
                        raise ProjectConflict('任务状态已更新，请刷新后重试')
                    return self.respond(202,active.resume_task(control[1]))
                if action == "model":
                    return self.respond(200, model.connect(data))
                if action in ('quark-gallery/review','quark-gallery/material'):
                    from .template_review import operate
                    if action=='quark-gallery/material':
                        body=json.loads(self.headers.get('X-Review','{}'))
                        return self.respond(200,operate(config,body,data=data,filename=filename))
                    return self.respond(200,operate(config,json.loads(data)))
                if action=='quark-gallery/preview':
                    from .quark_gallery import fetch_preview
                    body=json.loads(data)
                    return self.respond(200,fetch_preview(config,body.get('id') if isinstance(body,dict) else None))
                if action=='quark-gallery/adapt':
                    from .quark_runtime import create_runtime_pack
                    body=json.loads(data)
                    return self.respond(200,create_runtime_pack(body.get('code',''),body.get('sessionInput') or '平台按需读取用户选中的夸克模板并建立临时原版模板包'))
                if action=='template-index/import':
                    from .template_index import TemplateIndex,directory
                    entries=json.loads(data).get('entries')
                    if not isinstance(entries,list) or len(entries)>1000 or any(not isinstance(entry,dict) for entry in entries):raise ValueError('请提供不超过1000条的索引清单')
                    return self.respond(200,TemplateIndex(directory(config)).import_records(entries))
                if action == "model-test":
                    return self.respond(200, model.test())
                if action == 'model-capability':
                    from .agent.capabilities import test_capability
                    return self.respond(200,test_capability(model,settings,data))
                if action == 'model-diagnostics':
                    from .providers.diagnostics import diagnose
                    return self.respond(200,diagnose(model,active,data))
                if action=='image-model':
                    return self.respond(200,image_model.connect(data))
                if action=='settings/appearance':
                    value=Appearance.model_validate(json.loads(data)).model_dump(mode='json')
                    settings.setting('appearance',value)
                    return self.respond(200,value)
                if action=='create-document':
                    from .new_document import submit_document
                    result=submit_document(active,projects,benches,projects_lock,
                        lambda folder:Workbench(folder,config,None,model,image_model),
                        self.headers.get('X-Project-Token'),self.headers.get('X-Request-ID'),data)
                    return self.respond(202,result)
                if action == "new-project":
                    title = json.loads(data).get("title", "").strip()
                    if not 1 <= len(title) <= 100:
                        raise ValueError("项目名需为 1–100 字")
                    project_id = uuid4().hex
                    folder = projects / project_id
                    with projects_lock:
                        start_project(folder)
                        value = read_json(folder / "project.json")
                        value["brief"]["purpose"] = title
                        write_json(folder / "project.json", value)
                        benches[project_id] = Workbench(folder, config, None, model, image_model)
                    return self.respond(201, {"url": f"/p/{project_id}/"})
                job = active.submit(action, self.headers.get("X-Project-Token"), data, filename, source_id, origin,
                                    self.headers.get('X-Request-ID'),desktop_baseline_build_id=desktop_baseline_build_id)
                self.respond(202, job)
            except (Conflict, ProjectConflict) as exc:
                self.respond(409, {"error": str(exc)})
            except (ValueError, OSError) as exc:
                self.respond(400, {"error": str(exc)})

        def log_message(self, format, *args):
            if args and str(args[0]).startswith(("GET /api/state ", "GET /artifacts/")):
                return
            super().log_message(format, *args)

    with FileLease(bench.store.directory/'server.lock'), ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        host = f"127.0.0.1:{server.server_port}"
        print(f"工作台 http://{host}/  ·  {root}  ·  Ctrl+C 停止", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

