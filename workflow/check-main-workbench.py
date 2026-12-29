"""Read-only acceptance of current source on the main 8080 workbench; no model tasks."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tomllib
from urllib import request, parse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'app/src'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8080')
    parser.add_argument('--project', default=str(ROOT/'examples/workbench'))
    parser.add_argument('--output', default=str(ROOT/'tmp/main-workbench-acceptance.json'))
    args = parser.parse_args()
    endpoint = parse.urlsplit(args.url)
    if endpoint.scheme != 'http' or endpoint.hostname not in ('127.0.0.1','localhost') or endpoint.port != 8080 or endpoint.path not in ('','/'):
        parser.error('Main workbench acceptance requires loopback port 8080. Other ports are preview only.')
    base = args.url.rstrip('/')
    opener = request.build_opener(request.ProxyHandler({}))
    def data(path):
        with opener.open(base+path, timeout=30) as response: return response.read()
    def get(path): return json.loads(data(path))
    report = dict(status='failed', entry=base, checks=[], errors=[], modelCalls=0, businessWrites=0)
    def check(name, action):
        try:
            result = action()
            report['checks'].append(dict(name=name, status='passed', detail=result))
        except Exception as exc:
            report['errors'].append(dict(name=name, error=str(exc)))
    def same(actual, expected, message):
        if actual != expected: raise ValueError(message)
    from pptflow.runtime_identity import source_snapshot
    from pptflow.agent.routes import default_workflow, ROUTES, template_rules
    from pptflow.agent.inspection import registered_workflows, skill_detail
    from pptflow.template_library import catalog, manifests, public_file, snapshot, RETIRED_SVG_PACKS
    from pptflow.runtime import runtime
    config = runtime()
    if config.get('skillRegistry'):
        from pptflow.agent.skills import register_skill_pack
        register_skill_pack(config['skillRegistry'])
    def identity():
        value = get('/api/runtime')
        same(value['version'], tomllib.loads((ROOT/'app/pyproject.toml').read_text(encoding='utf-8'))['project']['version'], 'Running product version differs')
        same(Path(value['sourceRoot']), (ROOT/'app').resolve(), 'Running from another source directory')
        same(Path(value['mainProjectRoot']), Path(args.project).resolve(), 'Unexpected main project')
        same(value['port'], 8080, 'Unexpected service port')
        same(value['changedSinceStart'], [], 'Source changed after startup; restart 8080: '+', '.join(value['changedSinceStart']))
        same(value['startupFingerprint'], source_snapshot()[1], 'Startup fingerprint differs from current source')
        report['runtime'] = value
        return dict(processId=value['processId'], sourceFiles=value['sourceFiles'], fingerprint=value['startupFingerprint'])
    check('running identity and startup source', identity)
    def registry():
        state = get('/api/state')
        same(state['workflowRef'], default_workflow(config), 'Wrong default workflow')
        same(state['creationRoutes'], ROUTES, 'Stale route definitions')
        actual = get('/api/agent/workflows')['workflows']
        same(actual, registered_workflows(), 'Running workflow registry differs from source')
        refs = sorted({s['ref'] for w in actual for stage in w['stages'] for s in stage['skills']})
        for ref in refs:
            same(get('/api/agent/skills/'+ref), skill_detail(ref), 'Skill body/tools/provenance mismatch: '+ref)
        return dict(defaultWorkflow=state['workflowRef'], skills=refs, routes=[r['id'] for r in state['creationRoutes']])
    check('route and Skill registry', registry)
    def templates():
        actual = get('/api/template-library')
        same(sorted(RETIRED_SVG_PACKS.intersection(p['id'] for p in actual['templates'])), [], 'Retired SVG packs remain in the running new-task catalog')
        same(actual, catalog(), 'Template catalog differs from current manifests')
        same(snapshot('auto'), [], 'Bare auto snapshots must remain empty. Selection requires an outline.')
        for pack_id in RETIRED_SVG_PACKS:
            try: snapshot(pack_id)
            except ValueError: pass
            else: raise ValueError('Retired SVG pack can still be frozen for a new task: '+pack_id)
        packs = {p['id']:p for p in manifests()}
        rows = []
        for template in actual['templates']:
            cover = template['cover']
            expected = public_file(cover) if template['id'] in packs else ROOT/'app/web'/cover.lstrip('/')
            same(sha256(data(cover)).hexdigest(), sha256(expected.read_bytes()).hexdigest(), 'Template preview differs: '+template['id'])
            row = dict(id=template['id'], revision=template.get('revision'), drivers=template.get('supportedDrivers',[]))
            if template['id'] in packs: row['ruleHash'] = template_rules(packs[template['id']])['sha256']
            rows.append(row)
        get('/api/design-library'); get('/api/quark-gallery?mode=cached')
        from pptflow.resource_library import location, search
        if location(config).is_file():
            for view in ('templates','pages','assets'):
                current=get('/api/resource-library?view='+view+'&limit=1')
                expected=search(config,dict(view=view,limit=1))
                same(current['total'],expected['total'],'Different resource count: '+view)
                same([i['code'] for i in current['items']],[i['code'] for i in expected['items']],'Different resource origin: '+view)
        return rows
    from pptflow.production_scope import production_scope
    with production_scope(args.project):
        check('template rules, previews and PPT library read access', templates)
    def frontend():
        html = data('/').decode('utf-8')
        paths = set(re.findall(r'(?:src|href)="(/[^"?#]+\.(?:js|css))"', html))
        for path in paths:
            same(sha256(data(path)).hexdigest(), sha256((ROOT/'app/web'/path.lstrip('/')).read_bytes()).hexdigest(), 'Served frontend differs: '+path)
        if not paths: raise ValueError('No frontend assets found')
        return sorted(paths)
    check('served frontend files', frontend)
    def saved_projects():
        projects = get('/api/projects'); rows = []
        for project in projects:
            prefix = project['url'].rstrip('/')
            state = get(prefix+'/api/state')
            same(state['workflowRef'], default_workflow(config), 'Stale project entry: '+project['url'])
            same(state['creationRoutes'], ROUTES, 'Stale project routes: '+project['url'])
            runs = get(prefix+'/api/agent/runs'); steps = 0
            for run in runs:
                path = prefix+'/api/agent/runs/'+run['id']
                trace = get(path+'/trace')
                same(trace['runId'], run['id'], 'Trace bound to another task')
                for stage in trace['stageTrace']:
                    for step in stage['steps']:
                        detail = get(path+'/step?id='+parse.quote(step['id'], safe=''))
                        same(detail['stepId'], step['id'], 'Evidence bound to another operation')
                        steps += 1
            rows.append(dict(url=project['url'], returnedTasks=len(runs), readableSteps=steps, activeTasks=sum(r['status']=='running' for r in runs)))
        return rows
    check('existing projects, frozen task traces and exact evidence', saved_projects)
    def codex():
        from pptflow.agent.codex_driver import command
        value = command()
        if not value[0] or not Path(value[0]).is_file(): raise ValueError('Codex executable is unavailable')
        return dict(executable=value[0], modelExecution='not_run', mcp='implementation included in source fingerprint; dispatch covered by local tests')
    check('Codex executable and implementation availability', codex)
    report['status'] = 'passed' if not report['errors'] else 'failed'
    report['limitations'] = ['GET-only verification of code, registry, resources and saved evidence; no new model/PPT/Office execution', 'Historical frozen methods/results are retained; old outputs are not regenerated or promoted from preview projects', 'Saved-task checks cover records returned by the existing list API']
    output = Path(args.output); output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report['status']=='passed' else 1


if __name__ == '__main__': sys.exit(main())
