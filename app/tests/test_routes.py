"""Route selection fails before paid work and preserves frozen template authority."""
import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
from pptflow.agent.goal import GoalRequest
from pptflow.agent.routes import resolve_route,template_rules,tool_stage
from pptflow.agent.trace_flow import observability


class Routes(unittest.TestCase):
    def test_native_route_exposes_template_tools_instead_of_full_page_authoring(self):
        from pptflow.agent.codex_tools import PptTools
        with tempfile.TemporaryDirectory() as directory:
            metadata=dict(executionRoute={'id':'template-fill'},outlineSnapshot={'outline':{'pages':[{'slideId':'P01'}]}},
                templatePackages=[dict(id='original',mode='native-pptx',theme={},adaptation={'pages':[{'sourceSlide':1}]})])
            tools=PptTools(SimpleNamespace(folder=Path(directory),metadata=metadata,
                request=GoalRequest(goal='换内容',mode='create',driver='codex')))
            self.assertIn('ppt_fill_template_page',tools.calls)
            self.assertNotIn('ppt_write_page',tools.calls)
            self.assertNotIn('ppt_patch',tools.calls)

    def test_route_and_rule_source_do_not_depend_on_names_or_brand_keywords(self):
        pack=dict(id='original',revision=3,mode='native-pptx',rules=['保留真实品牌'],
                  adaptation=dict(pages=[dict(sourceSlide=1,textRoles={'4':'brand','5':'sample-logo'})]))
        request=GoalRequest(goal='换内容',mode='create',driver='codex')
        route=resolve_route(request,[pack]);self.assertEqual(route['id'],'template-fill')
        self.assertFalse(route['automaticModelRepairs'])
        self.assertEqual(route['ruleSources'][0]['pages'][0]['textRoles']['4'],'brand')
        frozen=deepcopy(route);pack['revision']=4
        self.assertEqual(frozen['ruleSources'][0]['revision'],3)
        self.assertNotEqual(template_rules(pack)['sha256'],frozen['ruleSources'][0]['sha256'])
        for selected in ('image-slide','svg-native'):
            with self.assertRaises(ValueError):resolve_route(request.model_copy(update={'route':selected}),[pack])
        self.assertEqual(resolve_route(GoalRequest(goal='改字',mode='improve'))['id'],'native-edit')

    def test_stage_follows_edit_or_current_operation(self):
        self.assertEqual(tool_stage('ppt_context','improve','planning'),'refinement')
        self.assertEqual(tool_stage('ppt_context','create','design'),'design')
        self.assertEqual(tool_stage('ppt_view','create','delivery'),'delivery')

    def test_scoped_edit_loads_edit_and_delivery_methods_not_creation_methods(self):
        from pptflow.agent.codex_driver import frozen_methods
        from pptflow.agent.stage_methods import production_bundle
        metadata=dict(skillBundle=production_bundle('presentation@16'),executionRoute={'id':'native-edit'})
        body,receipts=frozen_methods(metadata)
        self.assertEqual({r['ref'] for r in receipts},{'ppt-deck-editor@4','ppt-deliver@4'})
        self.assertNotIn('ppt-upstream-author@5',body)

    def test_timeline_does_not_sum_overlapping_steps_or_guess_model_assignment(self):
        trace=dict(status='completed',createdAt='2026-12-04T00:00:00+00:00',updatedAt='2026-12-04T00:00:12+00:00',
            stageTrace=[dict(id='delivery',steps=[dict(id='parent',title='导出',status='completed',service='Office',
                startedAt='2026-12-04T00:00:01+00:00',finishedAt='2026-12-04T00:00:11+00:00'),
                dict(id='child',title='检查',status='completed',service='本地检查',startedAt='2026-12-04T00:00:02+00:00',finishedAt='2026-12-04T00:00:10+00:00')])])
        summary=observability(trace,[])
        self.assertEqual(summary['elapsedSeconds'],12)
        self.assertEqual(summary['modelRequests'],0)
        self.assertEqual([s['startSeconds'] for s in summary['timeline']],[1,2])
        trace['finishedAt']=trace['updatedAt'];trace['updatedAt']='2026-12-04T00:10:00+00:00'
        self.assertEqual(observability(trace,[])['elapsedSeconds'],12)
