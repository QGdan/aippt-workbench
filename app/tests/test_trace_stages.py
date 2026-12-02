import json,sqlite3,unittest
from contextlib import contextmanager
from pptflow.agent.trace_stages import stage_trace


class Store:
    def __init__(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
        self.db.executescript('CREATE TABLE events(run_id,type,payload,created,seq);CREATE TABLE steps(run_id,name,result,files);')
    @contextmanager
    def connection(self):yield self.db
    def event(self,type,value,second):self.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('run',type,json.dumps(value),f'2026-12-02T10:00:{second:02d}+00:00',second))
    def receipt(self,name,value):self.db.execute('INSERT INTO steps VALUES(?,?,?,?)',('run',name,json.dumps(value),'{}'))


class StageTrace(unittest.TestCase):
    def test_configured_skill_is_not_falsely_reported_as_invoked(self):
        store=Store();store.event('stage.refinement',dict(progress=dict(stageId='refinement')),1)
        store.event('step.started',dict(activeStep='turn-01:native-template-review-1-P04',stage='检查真实页图'),2)
        store.receipt('turn-01:native-template-review-1-P04',dict(status='page_reviewed'))
        store.event('step.completed',dict(completedStep='turn-01:native-template-review-1-P04'),5)
        metadata=dict(skillBundle=dict(workflow=dict(stages=[dict(stageId='refinement',skills=['editor@1'])]),skills=[dict(skillId='editor',revision=1,title='精修方法',instructions='Frozen version')]))
        stages=stage_trace(store,None,dict(id='run',action='agent',status='completed'),metadata)
        stage=next(s for s in stages if s['id']=='refinement')
        self.assertEqual(stage['status'],'completed');self.assertEqual(stage['steps'][0]['seconds'],3)
        self.assertEqual(stage['invocations'],[]);self.assertEqual(stage['configuredSkills'][0]['instructions'],'Frozen version')
        self.assertEqual(next(s for s in stages if s['id']=='design')['status'],'not_run')

    def test_upload_receipts_stay_in_planning_and_interrupted_step_is_preserved(self):
        store=Store();store.event('step.started',dict(activeStep='publish',stage='保存上传资料'),1)
        stages=stage_trace(store,None,dict(id='run',action='upload',status='interrupted'),{})
        planning=next(s for s in stages if s['id']=='planning')
        self.assertEqual(planning['steps'][0]['status'],'interrupted')
        self.assertFalse(next(s for s in stages if s['id']=='production')['steps'])
