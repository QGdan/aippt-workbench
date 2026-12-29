"""Chapter reference reads through the stdio MCP adapter and broker, without a live server or model."""
import base64
from contextlib import redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from PIL import Image

from pptflow import mcp
from pptflow.agent.chapter_session import ScopedTools, scoped_context
from pptflow.agent.codex_driver import Broker
from pptflow.agent.goal import GoalRequest
from pptflow.agent.stage_methods import production_bundle
from pptflow.agent.tools import ToolContext


def rpc(broker,method,**params):
    """Replace only the HTTP transport with an in-memory dispatch to the real /mcp handler."""
    def send(request,timeout):
        handler=SimpleNamespace(path=request.selector,rfile=BytesIO(request.data),wfile=BytesIO(),
            headers={'Authorization':request.get_header('Authorization'),'Content-Length':len(request.data)},
            send_response=Mock(),send_header=Mock(),end_headers=Mock())
        broker.dispatch(handler)
        handler.wfile.seek(0)
        return handler.wfile
    message=dict(jsonrpc='2.0',id=1,method=method,params=params)
    with patch.object(mcp,'os',SimpleNamespace(environ={'PPTFLOW_CODEX_TOKEN':broker.token})), \
         patch.object(mcp,'sys',SimpleNamespace(stdin=StringIO(json.dumps(message)))), \
         patch.object(mcp.request,'build_opener',return_value=SimpleNamespace(open=send)), \
         redirect_stdout(StringIO()) as out:
        mcp.serve_stdio('http://127.0.0.1')
    return json.loads(out.getvalue())['result']


class ChapterReference(TestCase):
    def setUp(self):
        area=TemporaryDirectory();self.addCleanup(area.cleanup)
        root=Path(area.name)
        stream=BytesIO();Image.new('RGB',(8,5),'navy').save(stream,'PNG')
        self.png=stream.getvalue()
        self.reference=dict(slideId='anchor',sha256=sha256(self.png).hexdigest(),inherit='标题层级',avoid='照搬原文')
        self.order=dict(id='30-chapter-002',role='chapter',pages=['detail'],style={},sources=[],assets=[],
                        skills=['ppt-art-director','ppt-upstream-author'],designContract={'alignment':'left'},
                        visualReference=dict(self.reference,imageFile='other.png',notes='不应返回'))
        meta=dict(skillBundle=production_bundle('presentation@80'),executionRoute=dict(id='svg-native'),
                  outlineSnapshot=dict(outline=dict(pages=[dict(slideId='detail',title='本章')])),
                  layoutSelections={},contextContractVersion=4,svgTemplateContextVersion=1)
        def step(job,name,title,fn,files,mutates):
            self.assertFalse(mutates)
            return fn()
        self.ctx=ToolContext(SimpleNamespace(root=root,store=Mock(),_step=step),dict(id='local'),'codex',root/'run',
                             GoalRequest(goal='验证章节',mode='create',firstDraftOnly=True),{}, {},meta,None,lambda _:None)
        self.preview=self.ctx.folder/'orders/25-reference/preview.png'

    def chapter(self,order):
        broker=Broker(scoped_context(self.ctx,order))
        broker.tools.folder=self.ctx.folder/order['id']
        broker.tools=ScopedTools(broker.tools,order)
        return broker

    def test_only_assigned_chapter_gets_real_png_on_demand(self):
        broker=self.chapter(self.order)
        self.assertEqual(broker.ctx.metadata['designContract'],self.order['designContract'])
        self.assertNotIn('designContract',self.ctx.metadata)
        self.assertNotIn('chapterScope',self.ctx.metadata)
        catalog=rpc(broker,'tools/list')['tools']
        schema=next(t for t in catalog if t['name']=='ppt_context')['inputSchema']['properties']
        self.assertEqual(schema['visualReference']['type'],'boolean')
        self.assertIn('templatePath',schema)
        self.assertFalse(self.preview.exists())
        self.preview.parent.mkdir(parents=True);self.preview.write_bytes(self.png)
        args=dict(visualReference=True)
        result=rpc(broker,'tools/call',name='ppt_context',arguments=args)
        self.assertFalse(result['isError'],result)
        self.assertTrue(broker.tools.tools.reference_returned)
        label,image=result['content']
        self.assertEqual(json.loads(label['text']),dict(kind='visual-reference',**self.reference))
        self.assertEqual((image['type'],image['mimeType']),('image','image/png'))
        self.assertEqual(base64.b64decode(image['data'],validate=True),self.png)
        nested=dict(skillRef='ppt-upstream-author@22',tool='ppt_context',arguments=args)
        self.assertEqual(rpc(broker,'tools/call',name='ppt_invoke_skill',arguments=nested),result)
        self.assertEqual(self.preview.read_bytes(),self.png)
        self.assertTrue(rpc(broker,'tools/call',name='ppt_context',arguments=dict(slideId='anchor'))['isError'])

    def test_missing_changed_and_mixed_reads_do_not_fall_back_to_project_context(self):
        broker=self.chapter(self.order)
        def denied(**args):
            result=rpc(broker,'tools/call',name='ppt_context',arguments=args)
            self.assertTrue(result['isError'])
            self.assertEqual([p['type'] for p in result['content']],['text'])
            return result['content'][0]['text']
        self.assertIn('不可读取',denied(visualReference=True))
        self.preview.parent.mkdir(parents=True);self.preview.write_bytes(self.png)
        self.assertIn('单独调用',denied(visualReference=True,slideId='detail'))
        denied(visualReference=True,imageFile='other.png')
        self.assertFalse(rpc(broker,'tools/call',name='ppt_context',arguments=dict(visualReference=True))['isError'])
        self.preview.write_bytes(self.png+b'changed')
        self.assertIn('SHA-256',denied(visualReference=True))

    def test_parent_ordinary_resource_and_old_sessions_neither_list_nor_accept_selector(self):
        plain={k:v for k,v in self.order.items() if k!='visualReference'}
        resources=dict(self.order,role='resources',skills=['ppt-resources'])
        sessions={'parent':Broker(self.ctx),'ordinary':self.chapter(plain),'resources':self.chapter(resources)}
        with patch.dict(self.ctx.metadata,skillBundle=production_bundle('presentation@79')):
            sessions['old']=self.chapter(self.order)
        for label,broker in sessions.items():
            with self.subTest(session=label):
                self.assertNotIn('visualReference',json.dumps(rpc(broker,'tools/list')))
                self.assertTrue(rpc(broker,'tools/call',name='ppt_context',arguments={'visualReference':True})['isError'])
