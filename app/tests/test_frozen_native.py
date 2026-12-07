import json
import unittest
from unittest.mock import Mock, MagicMock
from pptflow.agent.goal import GoalRequest
from pptflow.agent.workbench import PersistentTasks, require_active_driver

class FrozenNativeTests(unittest.TestCase):
    def test_new_contract_and_historical_identity(self):
        self.assertEqual(GoalRequest(goal='test').driver, 'codex')
        self.assertEqual(GoalRequest.model_json_schema()['properties']['driver']['const'], 'codex')
        for data in (b'{"goal":"old"}', b'{"goal":"old","driver":"studio"}'):
            with self.assertRaisesRegex(ValueError, '原生Agent驱动已冻结'):
                require_active_driver(data)
        require_active_driver(b'{"goal":"new","driver":"codex"}')

    def test_schema_matches_active_request_and_legacy_color_is_accepted(self):
        from pptflow.runtime import APP,read_json
        self.assertEqual(read_json(APP/'schemas/GoalRequest.schema.json'),GoalRequest.model_json_schema())
        self.assertNotIn('designStyle',GoalRequest(goal='new').model_dump(mode='json'))
        old=dict(goal='old',driver='codex',designStyle='clay',workflowRef='presentation@21')
        self.assertEqual(GoalRequest.model_validate(old).designStyle,'clay')
        self.assertEqual(old['designStyle'],'clay')
        historical=GoalRequest.model_validate(dict(goal='old',mode='create',driver='codex',workflowRef='presentation@21'))
        self.assertFalse(historical.firstDraftOnly)
        self.assertNotIn('firstDraftOnly',historical.model_dump(mode='json'))
        self.assertTrue(GoalRequest(goal='first',mode='create',firstDraftOnly=True).model_dump(mode='json')['firstDraftOnly'])

    def test_web_template_selection_and_create_payload_without_removed_controls(self):
        import subprocess
        from pptflow.runtime import APP
        script=r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const web=process.argv[1],html=fs.readFileSync(path.join(web,'index.html'),'utf8');
const ids=new Set([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1])),elements=new Map();
for(const id of ['agent-driver','design-style'])assert.equal(ids.has(id),false);
assert.ok(html.includes('制作引擎：Codex · PPT 工具'));
for(const file of ['app.js','templates.js','outline.js','style.css'])assert.doesNotMatch(fs.readFileSync(path.join(web,file),'utf8'),/designStyle|design-picker|design-style|agent-driver|ppt-agent-driver/);
function element(){return {value:'auto',dataset:{},listeners:{},children:[],classList:{toggle(){}},setAttribute(){},append(...nodes){this.children.push(...nodes)},replaceChildren(...nodes){this.children=nodes},addEventListener(type,fn){this.listeners[type]=fn}};}
const byId=id=>{if(!ids.has(id))return null;if(!elements.has(id))elements.set(id,element());return elements.get(id)};
const storage=new Map([['ppt-agent-driver','studio'],['ppt-template:','old']]),writes=[];
const catalog=[{id:'new',title:'Codex',kind:'design',sourceKind:'builtin-svg',productionReady:true,supportedDrivers:['codex'],previewDrivers:[]},{id:'old',title:'Old',kind:'layout',sourceKind:'legacy-layout',productionReady:false,supportedDrivers:[],previewDrivers:['studio']}];
const context=vm.createContext({console,document:{getElementById:byId,querySelectorAll:()=>[],querySelector:()=>null,addEventListener(){},createElement:element},location:{pathname:'/'},localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>{storage.set(k,v);writes.push(k)},removeItem:k=>{storage.delete(k);writes.push(k)}},ResizeObserver:class{observe(){}},matchMedia:()=>({addEventListener(){}}),fetch:async url=>url==='/api/state'?new Promise(()=>{}):({ok:true,json:async()=>({templates:catalog})})});
for(const file of ['app.js','templates.js','outline.js'])vm.runInContext(fs.readFileSync(path.join(web,file),'utf8'),context,{filename:file});
(async()=>{
 await vm.runInContext('getTemplateCatalog()',context);
 assert.equal(vm.runInContext('currentTemplate()',context),'auto');
 assert.equal(storage.get('ppt-agent-driver'),'studio');assert.ok(!writes.includes('ppt-agent-driver'));
 for(const input of [{},{supportedDrivers:[]},{productionReady:true,supportedDrivers:[]},{productionReady:true,supportedDrivers:['studio']},{productionReady:false,supportedDrivers:['codex']}]){
  context.input=input;assert.equal(vm.runInContext('templateCanUse(input)',context),false);
 }
 assert.equal(vm.runInContext("chooseTemplate('old')",context),false);
 assert.equal(vm.runInContext("chooseTemplate('new')",context),true);
 const originalSubmit=vm.runInContext('submit',context),payloads=[];context.capture=async(action,body)=>payloads.push({action,body:JSON.parse(body)});
 vm.runInContext("state={model:{ready:true},workflowRef:'presentation@21'}; outlineDraft={revision:3,outline:{brief:{purpose:'test'}}};saveOutlineEdits=async()=>{};activateView=()=>{};submit=capture",context);
 await byId('compose-outline').listeners.click();
 assert.equal(payloads.length,1);assert.equal(payloads[0].action,'agent');
 assert.equal(payloads[0].body.workflowRef,'presentation@21');assert.equal(payloads[0].body.templateId,'new');
 assert.equal(payloads[0].body.outlineRevision,3);assert.equal(payloads[0].body.compositionStyle,'auto');
 assert.equal(payloads[0].body.firstDraftOnly,true);
 assert.equal('designStyle' in payloads[0].body,false);assert.equal('driver' in payloads[0].body,false);
 assert.equal(byId('outline-status').textContent,undefined);
 const requests=[];context.fetch=async(url,options)=>{requests.push({url,body:JSON.parse(options.body)});return {ok:true,json:async()=>({status:'completed'})}};
 context.crypto={randomUUID:()=> 'local-check'};
 vm.runInContext('controls=()=>{};setWorkflow=()=>{};workspaceStep=()=>{};waitForJob=async()=>{};draw=()=>{}',context);
 await originalSubmit('agent',JSON.stringify(payloads[0].body));
 assert.equal(requests.length,1);assert.equal(requests[0].url,'/api/agent');
 assert.equal(requests[0].body.driver,'codex');assert.equal('designStyle' in requests[0].body,false);
 assert.equal(requests[0].body.firstDraftOnly,true);
 console.log('Codex UI selection, removed DOM and create payload passed');
})().catch(e=>{console.error(e);process.exitCode=1});
'''
        result=subprocess.run(['node','-e',script,str(APP/'web')],capture_output=True,text=True,encoding='utf-8',timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_legacy_fixture_skips_before_submission(self):
        from test_agent_goal import GoalFixture
        bench = Mock()
        with self.assertRaisesRegex(unittest.SkipTest, '原生 Agent 测试已冻结'):
            GoalFixture().submit(bench)
        bench.submit.assert_not_called()

    def test_codex_dispatch_uses_current_driver(self):
        from unittest.mock import patch
        from pptflow.agent.goal import run_goal
        request = GoalRequest(goal='test')
        with patch('pptflow.agent.codex_driver.run_codex', return_value='ok') as run:
            self.assertEqual(run_goal('bench', 'job', request, {}, None, None), 'ok')
        run.assert_called_once_with('bench', 'job', request, {}, None)

    def test_historical_progress_is_read_only(self):
        from pptflow.agent.progress import execution_state
        store = Mock()
        store.get.return_value = dict(action='agent', status='interrupted', stage='old')
        store.connection.return_value = MagicMock()
        db = store.connection.return_value.__enter__.return_value
        db.execute.return_value.fetchall.return_value = []
        store.request.return_value = ({}, b'{"goal":"old"}')
        old = execution_state(store, '.', 'missing-test-run')
        self.assertFalse(old['canResume'])
        self.assertTrue(old['readOnly'])
        self.assertIn('已冻结', old['readOnlyReason'])
        store.request.return_value = ({}, b'{"goal":"new","driver":"codex"}')
        new = execution_state(store, '.', 'missing-test-run')
        self.assertTrue(new['canResume'])
        self.assertFalse(new['readOnly'])

    def test_submit_rejects_before_model_or_store(self):
        bench = PersistentTasks()
        bench.store = Mock()
        with self.assertRaisesRegex(ValueError, '原生Agent驱动已冻结'):
            bench.submit('agent', '', b'{"goal":"test","driver":"studio"}', '', '', '')
        bench.store.assert_not_called()

    def test_resume_and_reply_do_not_mutate_historical_task(self):
        from threading import Lock
        bench = PersistentTasks()
        bench.root = 'project'
        bench.lock = Lock()
        bench.store = Mock()
        bench.store.get.return_value = {'action': 'agent'}
        bench.store.request.return_value = ({}, b'{"goal":"old"}')
        for run in (lambda: bench.resume_task('old'), lambda: bench.reply_task('old', {}, 'id')):
            with self.assertRaisesRegex(ValueError, '原生Agent驱动已冻结'):
                run()
        bench.store.resume.assert_not_called()
        bench.store.reply.assert_not_called()

from test_agent_goal import GoalFixture


class ConfiguredWorkflowTests(GoalFixture):
    def test_new_requests_share_state_default_and_explicit_refs_stay_frozen(self):
        from unittest.mock import patch
        from pptflow.runtime import sha256
        from pptflow.agent.routes import DEFAULT_WORKFLOW
        bench=self.bench()
        outline=dict(revision=1,outline={'pages':[{'slideId':'cover','title':'Local metadata'}]})
        with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()),patch('pptflow.planning.draft.read_outline',return_value=outline):
            cases=[
                ('presentation@21',None,'presentation@21'),
                ('presentation@21','presentation@22','presentation@22'),
                (None,None,DEFAULT_WORKFLOW),('',None,DEFAULT_WORKFLOW)]
            for index,(configured,explicit,expected,mode) in enumerate([(*case,mode) for case in cases for mode in ('create','improve')]):
                if configured is None:bench.config.pop('defaultWorkflow',None)
                else:bench.config['defaultWorkflow']=configured
                data=dict(goal='local metadata only',mode=mode)
                if mode=='create':data.update(outlineRevision=1,templateId='business-review')
                if explicit:data['workflowRef']=explicit
                state_default=bench.state()['workflowRef']
                job=bench.submit('agent',sha256(self.root/'project.json'),json.dumps(data).encode(),'','','','config-'+str(index))
                metadata,saved=bench.store.request(self.root,job['id'])
                self.assertEqual(json.loads(saved)['workflowRef'],expected)
                self.assertEqual(metadata['skillBundle']['workflow']['revision'],int(expected.split('@')[1]))
                if not explicit:self.assertEqual(json.loads(saved)['workflowRef'],state_default)
                before=bench.store.request(self.root,job['id'])
                bench.config['defaultWorkflow']='presentation@20'
                self.assertEqual(bench.store.request(self.root,job['id']),before)
                self.assertEqual(bench.submit('agent',sha256(self.root/'project.json'),saved,'','','','config-'+str(index))['id'],job['id'])
                bench.store.update(self.root,job['id'],status='cancelled')


if __name__ == '__main__':
    unittest.main()
