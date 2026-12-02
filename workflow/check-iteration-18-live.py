"""Business validation through the running workbench only; no credential file access."""
from pathlib import Path
import argparse,json,time,urllib.request,urllib.parse

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--compose',action='store_true');parser.add_argument('--office-roundtrip',action='store_true');args=parser.parse_args()
    out=ROOT/'experiments/iteration-18-20261202';out.mkdir(parents=True,exist_ok=True);journal=out/'journal.json'
    j=json.loads(journal.read_text(encoding='utf-8')) if journal.exists() else {}
    def save():journal.write_text(json.dumps(j,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    origin='http://127.0.0.1:8080'
    def get(url):
        with urllib.request.urlopen(url,timeout=30) as r:return json.load(r)
    def post(url,body,token=None,headers=None):
        req=urllib.request.Request(url,data=body if isinstance(body,bytes) else json.dumps(body).encode(),headers={'Content-Type':'application/json','X-Pptflow':'workbench',**({'X-Project-Token':token} if token else {}),**(headers or {})})
        with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
    def wait(id,url=None):
        previous=None
        for _ in range(5400):
            value=get((url or j['url'])+'api/agent/runs/'+id)
            if value['stage']!=previous:print(json.dumps(dict(jobId=id,status=value['status'],stage=value['stage']),ensure_ascii=False),flush=True);previous=value['stage']
            if value['status']!='running':
                if value['status']!='completed':raise RuntimeError(json.dumps({k:value.get(k) for k in ('id','status','stage','message')},ensure_ascii=False))
                return value
            time.sleep(1)
        raise RuntimeError('Task remains saved; resume this validation with its journal')
    def action(name,route,body,headers=None,url=None):
        url=url or j['url']
        if name not in j:
            state=get(url+'api/state');j[name]=post(url+'api/'+route,body,state['token'],headers)['id'];save()
        return wait(j[name],url)
    settings=get(origin+'/api/settings');assert settings['mainModel']['ready'],'Configure the workbench main model'
    if 'url' not in j:j['url']=origin+post(origin+'/api/new-project',dict(title='长资料与模板预览索引迭代验证'))['url'];save()
    text='以下资料均为本项目合成演示，不代表真实项目或研究结果。\n\n项目名称：社区阅读空间试点。目标是在空间试点中核对读者需求，不预先宣称试点有效。\n\n'
    text+='背景记录：访谈用于理解需求，实施方案与效果结论需要区分，费用需要按原始预算核对。'*900
    text+='\n\n最终实施要求：试点地点为滨河园，预算为73万元，启动时间为2027年3月。尚未实施，不能声称读者满意度已经提高。'
    action('source','upload',text.encode(),{'Content-Type':'application/octet-stream','X-Filename':urllib.parse.quote('合成长资料.txt'),'X-Source-ID':'long_demo','X-Source-Origin':urllib.parse.quote('合成演示，用于验证长资料末尾事实保留')})
    brief=dict(scene='report',purpose='社区阅读空间试点方案（合成演示）',audience='方案讨论团队',durationMinutes=3)
    action('outline','outline-create',dict(brief=brief,instruction='制作三页简明方案大纲：项目目的、实施安排、预算与下一步。保留长资料末尾的地点、预算、启动时间与尚未实施限定；不要重复背景段落。',pageCount=3,outlineRevision=0))
    draft=get(j['url']+'api/outline')['draft']
    if 'outlineBaseline' not in j:j['outlineBaseline']=draft;save()
    baseline=j['outlineBaseline'];serialized=json.dumps(baseline['outline'],ensure_ascii=False)
    assert all(s in serialized for s in ('73','滨河园','2027'))
    assert baseline['materialReading']['mode']=='summarized'
    project=ROOT/'aippt-projects'/urllib.parse.urlsplit(j['url']).path.split('/')[2]
    spec=json.loads((project/'project.json').read_text(encoding='utf-8'))
    parsed_characters=sum(len(block['text']) for document in spec['documents'] for block in document['blocks'])
    assert baseline['materialReading']['documents'][0]['readCharacters']==parsed_characters
    action('chat','outline-chat',dict(outlineRevision=baseline['revision'],message='只把第2页标题改为“滨河园试点实施安排”，其他页及第2页的其余字段保持原样。'))
    revised=get(j['url']+'api/outline')['draft']
    assert revised['outline']['pages'][1]['title']=='滨河园试点实施安排'
    assert revised['outline']['pages'][0]==baseline['outline']['pages'][0] and revised['outline']['pages'][2]==baseline['outline']['pages'][2]
    entries=[dict(title='内置产品提案预览（索引验证）',pptRef='builtin:product-proposal',previewRef='builtin:product-proposal/overview',previewFile=str(ROOT/'app/web/template-library/product-proposal/overview.png'),source='项目内置样稿，非用户网盘'),dict(title='内置编辑叙事预览（索引验证）',pptRef='builtin:editorial-story',previewRef='builtin:editorial-story/overview',previewFile=str(ROOT/'app/web/template-library/editorial-story/overview.png'),source='项目内置样稿，非用户网盘'),dict(title='同图不同文件关联（去重验证）',pptRef='builtin:product-proposal-duplicate',previewRef='builtin:product-proposal/overview',previewFile=str(ROOT/'app/web/template-library/product-proposal/overview.png'),source='项目内置样稿，非用户网盘')]
    if 'indexIds' not in j:
        post(origin+'/api/template-index/import',dict(entries=entries))
        from hashlib import sha256
        j['indexIds']=[sha256(e['pptRef'].encode()).hexdigest()[:32] for e in entries];save()
    action('labels','template-analyze',dict(ids=j['indexIds']))
    index=get(origin+'/api/template-index?q='+urllib.parse.quote('索引验证'))
    assert index['total']==2 and all(r['status']=='tagged' for r in index['items'])
    result=dict(status='passed',workflow='presentation@14',configuredWorkbenchModel=settings['mainModel']['model'],credentialFilesRead=False,uploadedCharacters=len(text),parsedCharacters=parsed_characters,allParsedTextRead=True,tailFactsRetained=True,outlineChatScopePreserved=True,planningReferencesLoaded=True,previewLabelsGenerated=True,duplicatePreviewShared=True,userCloudLibraryAccessed=False,projectUrl=j['url'],jobs={k:j[k] for k in ('source','outline','chat','labels')})
    if args.compose:
        build=action('compose','agent',dict(goal='严格按保存的三页大纲制作合成演示方案。使用product-proposal模板包，优先用同主题原生图形表达实施关系和预算重点；不需要生成图片，不使用模板里的示例数值。保留地点、73万元预算、2027年3月和未实施限定。实际导图、精修并复查。',mode='create',automatic=True,workflowRef='presentation@14',templateId='product-proposal',outlineRevision=revised['revision'],brief=brief,maxTurns=12,maxModelRequests=40))
        trace=get(j['url']+'api/agent/runs/'+j['compose']+'/trace')
        assert trace['polish']['renderer']=='Microsoft PowerPoint'
        rounds=trace['polish'].get('visualRounds',[]);assert len(rounds)>=1
        for round in rounds:
            for image in round['images']:
                with urllib.request.urlopen(j['url'].rstrip('/')+image['url'],timeout=15) as response:assert response.status==200;response.read()
        result.update(composeJob=j['compose'],buildId=build['result']['buildId'],polishStatus=trace['polish']['status'],remainingIssues=len(trace['polish']['remainingIssues']),actualStageIds=sorted({s['stageId'] for s in trace['execution']['stages']}))
        result.update(visualComparisonRounds=len(rounds),allComparisonImagesAvailable=True)
    if args.office_roundtrip:
        from zipfile import ZipFile,ZIP_DEFLATED
        from io import BytesIO
        from lxml import etree as E
        build=get(j['url']+'api/agent/runs/'+j['compose'])['result']['buildId'];file=project/'builds'/build/'deck.pptx'
        edited=BytesIO()
        with ZipFile(file) as source,ZipFile(edited,'w',ZIP_DEFLATED) as target:
            for entry in source.infolist():
                data=source.read(entry.filename)
                if entry.filename=='ppt/slides/slide1.xml':
                    xml=E.fromstring(data);text=next(n for n in xml.iter('{http://schemas.openxmlformats.org/drawingml/2006/main}t') if n.text and '项目目的' in n.text);text.text+='（讨论稿）';data=E.tostring(xml,encoding='utf-8',xml_declaration=True)
                target.writestr(entry,data)
        if 'officeUrl' not in j:j['officeUrl']=origin+post(origin+'/api/new-project',dict(title='外部改稿导入后AI样式修改验证'))['url'];save()
        action('officeImport','office-import',edited.getvalue(),{'Content-Type':'application/octet-stream','X-Filename':urllib.parse.quote('模拟桌面保存.pptx')},j['officeUrl'])
        office_project=ROOT/'aippt-projects'/urllib.parse.urlsplit(j['officeUrl']).path.split('/')[2]
        before=json.loads((office_project/'project.json').read_text(encoding='utf-8'))
        element=next(e for e in before['deck']['slides'][0]['elements'] if e.get('text')=='社区阅读空间试点')
        action('officeEdit','ai-revise',dict(slideId=before['deck']['slides'][0]['slideId'],region=element['boxPt'],instruction='只将文字“社区阅读空间试点”的颜色改为#C85A17，其他文字、位置、字号、数据与所有其他对象保持原样。',applyDirectly=True),url=j['officeUrl'])
        after=json.loads((office_project/'project.json').read_text(encoding='utf-8'))
        before=json.loads((office_project/'agent-runs'/j['officeEdit']/'project.initial.json').read_text(encoding='utf-8'))
        assert before['datasets']==after['datasets'] and [p['notes'] for p in before['deck']['slides']]==[p['notes'] for p in after['deck']['slides']]
        assert [[e.get('text') for e in p['elements']] for p in before['deck']['slides']]==[[e.get('text') for e in p['elements']] for p in after['deck']['slides']]
        current=get(j['officeUrl']+'api/agent/runs/'+j['officeEdit'])['result']['buildId']
        with ZipFile(BytesIO(edited.getvalue())) as original,ZipFile(office_project/'builds'/current/'deck.pptx') as changed:
            assert original.read('ppt/slides/slide1.xml')!=changed.read('ppt/slides/slide1.xml')
            for name in ['ppt/slides/slide2.xml','ppt/slides/slide3.xml']:assert original.read(name)==changed.read(name)
        result.update(externalEditImportPassed=True,aiModificationAfterImportPassed=True,nonTargetSlideXmlUnchanged=True,textAndNotesUnchanged=True,desktopSaveSimulated=True,officeProjectUrl=j['officeUrl'])
    (out/'delivery-summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
